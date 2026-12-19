"""Panel interface for the homelab dashboard: how a new data source plugs in without editing the dashboard.

Two ways to add a panel, both picked up automatically on the next page load:

1. A JSON file `*.panel.json` that follows `panel.schema.json` (no code). It says which documents it reads
   (`match`), how to turn them into a health level, and which numbers and tables to show.
2. A Python file in `oran_homelab/plugins/` (or a folder passed with `--plugins`) that defines either
   `PANELS = [PanelSubclass(), ...]` or `def register(registry): registry.add(...)`.

A panel belongs to one `area` of the setup (radio, clock, core, gnb, ues, tests, spec, host). The overview page rolls the
panels of each area up into one health level and the areas into a single health status for the whole setup.
Panel code never builds HTML. It returns data (`Status` and a list of widget dicts) and the page draws it.
Everything here uses the standard library only.
"""

from __future__ import annotations

import json
import os
import re
import traceback
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

SCHEMA_ID = "oran-panel/1"
SCHEMA_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "panel.schema.json")

# Health levels. Only OK, WARN and FAIL take part in the roll-up. INFO is a number to look at (for example spec
# coverage) and UNKNOWN means no data has arrived yet; neither makes the setup look healthy or broken.
OK, WARN, FAIL, INFO, UNKNOWN = "ok", "warn", "fail", "info", "unknown"
LEVELS = (OK, WARN, FAIL, INFO, UNKNOWN)
_SEVERITY = {FAIL: 3, WARN: 2, OK: 1}

# Areas of the setup, in the order the overview shows them. `fill` tells the user what feeds an empty area.
AREAS: dict[str, dict[str, str]] = {
    "radio": {"title": "Radio", "fill": "Run `oran-homelab doctor --json > runs/doctor.json` with the SDR plugged in."},
    "clock": {"title": "Clock", "fill": "Run the doctor with clock = external or gpsdo in homelab.toml, or add a clock panel."},
    "core": {"title": "Core network", "fill": "Run `oran-homelab trace --json` on gNB and Open5GS logs."},
    "gnb": {"title": "gNB", "fill": "Run `oran-homelab trace --json` on a gNB log."},
    "ues": {"title": "UEs and attach", "fill": "Attach a phone or srsUE, then run `oran-homelab trace --json` on the logs."},
    "tests": {"title": "Tests", "fill": "Write `oran-soak --json` output into the runs folder."},
    "spec": {"title": "Spec gaps", "fill": "Run `python -m spec_coverage scan --json` and save the output in the runs folder."},
    "host": {"title": "Host and config", "fill": "Run the doctor."},
}


@dataclass
class Run:
    """One JSON document from the data folder."""
    id: str            # path relative to the data folder, with forward slashes
    time: str          # ISO timestamp from the document, else the file's modification time
    doc: Any
    path: str = ""


@dataclass
class Context:
    root: str
    runs: list[Run]    # every JSON document in the data folder, oldest first
    now: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class Status:
    level: str = UNKNOWN
    summary: str = ""
    metrics: list[dict] = field(default_factory=list)   # [{"label": "Satellites", "value": 9, "unit": ""}]
    hint: str = ""                                      # what to do next; shown on the overview when level is warn/fail/unknown

    def to_dict(self) -> dict:
        return {"level": self.level, "summary": self.summary, "metrics": self.metrics, "hint": self.hint}


class Panel:
    """Base class for Python panels. Override `accepts`, `status` and optionally `view`.

    `status` and `view` receive the panel's runs (documents it accepted), oldest first. A live data source that is
    not a file in the data folder can override `collect` instead and return its own `Run` objects.
    """
    id = ""                       # unique, lowercase letters digits and hyphens
    title = ""
    area = "host"                 # one of AREAS
    order = 100                   # lower first within the area
    description = ""              # one line shown on the panel page
    stale_after_hours: float | None = None   # a passing panel turns to warn when its newest run is older than this

    def accepts(self, doc: Any) -> bool:
        return False

    def collect(self, ctx: Context) -> list[Run]:
        return [r for r in ctx.runs if self.accepts(r.doc)]

    def status(self, runs: list[Run]) -> Status:
        raise NotImplementedError

    def view(self, runs: list[Run]) -> list[dict]:
        """Widgets for the panel page. See WIDGETS."""
        return []


# Widget dicts a panel's `view` may return. The page draws these generically, so adding a panel never needs new HTML.
# A table cell is a plain value or {"text": ..., "level": "ok|warn|fail|info", "href": optional http(s) or #/ link}.
WIDGETS = {
    "text": {"text": "str"},
    "stat": {"label": "str", "value": "any", "unit": "str?", "level": "level?"},
    "kv": {"title": "str?", "items": "[[label, value]]"},
    "table": {"title": "str?", "columns": "[str]", "rows": "[[cell]]"},
    "list": {"title": "str?", "items": "[str]"},
    "series": {"title": "str?", "unit": "str?", "points": "[{t: iso time, v: number}]"},
    "image": {"title": "str?", "src": "same-origin URL of an image or SVG", "alt": "str"},
}


def clean_widgets(widgets: Any) -> list[dict]:
    """Drop anything the page cannot draw instead of letting one bad widget blank the panel."""
    out = []
    for w in widgets if isinstance(widgets, list) else []:
        if isinstance(w, dict) and w.get("type") in WIDGETS:
            out.append(w)
        else:
            out.append({"type": "text", "text": f"(ignored a widget of unknown type: {w.get('type') if isinstance(w, dict) else type(w).__name__})"})
    return out


def rollup(levels) -> str:
    """Worst of ok/warn/fail; unknown when there is nothing to judge."""
    judged = [lv for lv in levels if lv in _SEVERITY]
    return max(judged, key=lambda lv: _SEVERITY[lv]) if judged else UNKNOWN


# ---------- paths ----------

def get_path(doc: Any, path: str) -> list:
    """Values at a dotted path. A `*` segment fans out over a list (or a dict's values). Missing parts yield nothing."""
    cur = [doc]
    for seg in path.split(".") if path else []:
        nxt = []
        for c in cur:
            if seg == "*":
                nxt.extend(c if isinstance(c, list) else list(c.values()) if isinstance(c, dict) else [])
            elif isinstance(c, dict) and seg in c:
                nxt.append(c[seg])
            elif isinstance(c, list) and seg.isdigit() and int(seg) < len(c):
                nxt.append(c[int(seg)])
        cur = nxt
    return cur


def first(doc: Any, path: str, default=None):
    v = get_path(doc, path)
    return v[0] if v else default


_TMPL = re.compile(r"\{([\w.*\-]+)\}")


def fill(template: str, doc: Any) -> str:
    def sub(m):
        v = get_path(doc, m.group(1))
        return ", ".join(str(x) for x in v) if v else "?"
    return _TMPL.sub(sub, template)


# ---------- JSON schema subset (the panel schema uses only these keywords) ----------

def validate(value: Any, schema: dict, where: str = "$") -> list[str]:
    """Check `value` against the subset of JSON Schema used by panel.schema.json. Returns problems, empty when fine."""
    errs: list[str] = []
    t = schema.get("type")
    kinds: dict[str, Any] = {"object": dict, "array": list, "string": str, "number": (int, float), "integer": int, "boolean": bool}
    if t and not (isinstance(value, kinds[t]) and not (t in ("number", "integer") and isinstance(value, bool))):
        return [f"{where}: expected {t}"]
    if "enum" in schema and value not in schema["enum"]:
        errs.append(f"{where}: must be one of {schema['enum']}")
    if "const" in schema and value != schema["const"]:
        errs.append(f"{where}: must be {schema['const']!r}")
    if "pattern" in schema and isinstance(value, str) and not re.search(schema["pattern"], value):
        errs.append(f"{where}: does not match {schema['pattern']}")
    if "minimum" in schema and isinstance(value, (int, float)) and value < schema["minimum"]:
        errs.append(f"{where}: must be at least {schema['minimum']}")
    if isinstance(value, dict):
        for k in schema.get("required", []):
            if k not in value:
                errs.append(f"{where}: missing '{k}'")
        props = schema.get("properties", {})
        for k, v in value.items():
            if k in props:
                errs += validate(v, props[k], f"{where}.{k}")
            elif schema.get("additionalProperties") is False:
                errs.append(f"{where}: unknown key '{k}'")
    if isinstance(value, list) and "items" in schema:
        for i, v in enumerate(value):
            errs += validate(v, schema["items"], f"{where}[{i}]")
    return errs


def load_schema() -> dict:
    with open(SCHEMA_PATH, encoding="utf-8") as f:
        return json.load(f)


# ---------- panels declared in JSON ----------

def _levels_for(health: dict, values: list) -> str:
    """Map document values to a level using the panel's ok/warn/fail/info lists. A value nobody listed counts as warn."""
    if not values:
        return UNKNOWN
    found = []
    for v in values:
        s = str(v).lower()
        found.append(next((lv for lv in (FAIL, WARN, OK, INFO) if s in [str(x).lower() for x in health.get(lv, [])]), WARN))
    judged = rollup(found)
    return judged if judged != UNKNOWN else INFO


class JsonPanel(Panel):
    """A panel defined entirely by a `*.panel.json` file."""

    def __init__(self, spec: dict, source: str = ""):
        self.spec, self.source = spec, source
        self.id, self.title, self.area = spec["id"], spec["title"], spec["area"]
        self.order = spec.get("order", 100)
        self.description = spec.get("description", "")
        self.stale_after_hours = spec.get("stale_after_hours")

    def accepts(self, doc: Any) -> bool:
        if not isinstance(doc, dict):
            return False
        return all(any(str(v).lower() == str(want).lower() for v in get_path(doc, k)) for k, want in self.spec["match"].items())

    def _tmpl(self, key: str, doc: Any, default: str = "") -> str:
        t = self.spec.get(key)
        return fill(t, doc) if t else default

    def status(self, runs: list[Run]) -> Status:
        if not runs:
            return Status(UNKNOWN, "No data yet.", hint=self.spec.get("hint", ""))
        doc = runs[-1].doc
        spec = self.spec
        level = INFO
        if "health" in spec:
            level = _levels_for(spec["health"], get_path(doc, spec["health"]["path"]))
        metrics = []
        for m in spec.get("metrics", []):
            v = first(doc, m["path"])
            metrics.append({"label": m["label"], "value": v, "unit": m.get("unit", "")})
        summary = self._tmpl("summary", doc, f"{len(runs)} run(s), newest {runs[-1].time}")
        return Status(level, summary, metrics, self.spec.get("hint", "") if level in (WARN, FAIL) else "")

    def view(self, runs: list[Run]) -> list[dict]:
        if not runs:
            return [{"type": "text", "text": self.spec.get("hint") or "No matching document in the runs folder yet."}]
        doc = runs[-1].doc
        out: list[dict] = [{"type": "kv", "title": "Newest run", "items": [["file", runs[-1].id], ["time", runs[-1].time]]}]
        for t in self.spec.get("tables", []):
            rows = []
            for item in get_path(doc, t["path"]):
                rows.append([self._cell(c, item) for c in t["columns"]])
            out.append({"type": "table", "title": t.get("title"), "columns": [c["label"] for c in t["columns"]], "rows": rows})
        for s in self.spec.get("series", []):
            pts = []
            for r in runs:
                v = first(r.doc, s["path"])
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    pts.append({"t": r.time, "v": v})
            out.append({"type": "series", "title": s.get("title"), "unit": s.get("unit", ""), "points": pts})
        return out

    def _cell(self, col: dict, item: Any):
        v = first(item, col["path"]) if col.get("path") else item
        if "health" in col:
            return {"text": "" if v is None else str(v), "level": _levels_for(col["health"], [v]) if v is not None else UNKNOWN}
        return "" if v is None else v


# ---------- registry ----------

class Registry:
    def __init__(self):
        self._panels: dict[str, Panel] = {}
        self.errors: list[str] = []   # problems loading plugins; shown on the page, never fatal

    def add(self, panel: Panel) -> None:
        if not re.fullmatch(r"[a-z0-9][a-z0-9\-]*", panel.id or ""):
            raise ValueError(f"panel id {panel.id!r} must be lowercase letters, digits and hyphens")
        if panel.area not in AREAS:
            raise ValueError(f"panel {panel.id}: unknown area {panel.area!r} (use one of {', '.join(AREAS)})")
        if panel.id in self._panels:
            raise ValueError(f"panel id {panel.id!r} is already registered")
        self._panels[panel.id] = panel

    def panels(self) -> list[Panel]:
        order = list(AREAS)
        return sorted(self._panels.values(), key=lambda p: (order.index(p.area), p.order, p.id))

    def get(self, panel_id: str) -> Panel | None:
        return self._panels.get(panel_id)

    # -- loading --

    def load_json_panel(self, path: str) -> None:
        try:
            with open(path, encoding="utf-8") as f:
                spec = json.load(f)
            problems = validate(spec, load_schema())
            if problems:
                raise ValueError("; ".join(problems[:4]))
            self.add(JsonPanel(spec, path))
        except Exception as e:  # a bad plugin must not take the dashboard down
            self.errors.append(f"{path}: {e}")

    def load_python_plugin(self, path: str) -> None:
        import importlib.util
        name = "oran_plugin_" + re.sub(r"\W", "_", os.path.abspath(path))
        try:
            spec = importlib.util.spec_from_file_location(name, path)
            if spec is None or spec.loader is None:
                raise ImportError("not a loadable Python file")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            if hasattr(mod, "register"):
                mod.register(self)
            for p in getattr(mod, "PANELS", []):
                self.add(p)
        except Exception as e:
            self.errors.append(f"{path}: {e}")

    def load_dir(self, folder: str, python: bool, json_panels: bool = True) -> None:
        if not os.path.isdir(folder):
            return
        for name in sorted(os.listdir(folder)):
            path = os.path.join(folder, name)
            if json_panels and name.endswith(".panel.json"):
                self.load_json_panel(path)
            elif python and name.endswith(".py") and not name.startswith("_"):
                self.load_python_plugin(path)

    # -- running --

    def evaluate(self, ctx: Context, with_view: str | None = None) -> list[dict]:
        out = []
        for p in self.panels():
            entry = {"id": p.id, "title": p.title, "area": p.area, "order": p.order, "description": p.description}
            try:
                runs = p.collect(ctx)
                st = p.status(runs)
                if st.level not in LEVELS:
                    raise ValueError(f"status level {st.level!r} is not one of {LEVELS}")
                updated = runs[-1].time if runs else None
                if st.level == OK and p.stale_after_hours and updated:
                    age = _age_hours(updated, ctx.now)
                    if age is not None and age > p.stale_after_hours:
                        st = Status(WARN, f"{st.summary} (stale: newest data is {age:.0f} h old)", st.metrics, "Collect fresh data.")
                entry.update(status=st.to_dict(), updated=updated, run_id=runs[-1].id if runs else None, runs=len(runs))
                if with_view == p.id:
                    entry["widgets"] = clean_widgets(p.view(runs))
            except Exception as e:
                entry.update(status=Status(WARN, f"Panel crashed: {e}", hint=f"Fix the plugin for panel '{p.id}'.").to_dict(),
                             updated=None, run_id=None, runs=0, error=traceback.format_exc(limit=3))
            out.append(entry)
        return out

    def overview(self, ctx: Context) -> dict:
        panels = self.evaluate(ctx)
        areas = []
        for aid, meta in AREAS.items():
            ps = [p for p in panels if p["area"] == aid]
            level = rollup(p["status"]["level"] for p in ps)
            areas.append({"id": aid, "title": meta["title"], "level": level, "fill": meta["fill"], "panels": [p["id"] for p in ps],
                          "updated": max((p["updated"] for p in ps if p["updated"]), default=None)})
        overall = rollup(a["level"] for a in areas)
        attention = [{"panel": p["id"], "title": p["title"], "area": p["area"], "level": p["status"]["level"],
                      "summary": p["status"]["summary"], "hint": p["status"]["hint"]}
                     for p in panels if p["status"]["level"] in (FAIL, WARN)]
        attention.sort(key=lambda a: -_SEVERITY[a["level"]])
        missing = [{"area": a["id"], "title": a["title"], "fill": a["fill"]} for a in areas if a["level"] == UNKNOWN]
        counts = {lv: sum(1 for p in panels if p["status"]["level"] == lv) for lv in LEVELS}
        return {"overall": overall, "areas": areas, "panels": panels, "attention": attention, "missing": missing, "counts": counts,
                "plugin_errors": self.errors, "root": ctx.root, "generated_at": ctx.now.strftime("%Y-%m-%dT%H:%M:%SZ")}


def _age_hours(iso: str, now: datetime) -> float | None:
    try:
        t = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    except ValueError:
        return None
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return (now - t).total_seconds() / 3600


def build_registry(root: str, extra_plugin_dirs: list[str] | None = None) -> Registry:
    """Built-in plugins, then `<data>/panels/*.panel.json`, then any folders passed with --plugins.

    Python files are only executed from the built-in folder and from --plugins folders, never from the data folder,
    because that folder often holds files copied from elsewhere.
    """
    reg = Registry()
    here = os.path.dirname(os.path.abspath(__file__))
    reg.load_dir(os.path.join(here, "plugins"), python=True)
    reg.load_dir(os.path.join(root, "panels"), python=False)
    for d in extra_plugin_dirs or []:
        reg.load_dir(os.path.abspath(os.path.expanduser(d)), python=True)
    return reg
