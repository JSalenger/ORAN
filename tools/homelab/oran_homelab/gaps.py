"""Gap tracker: what the gNB is still missing, grouped by protocol and by how much it matters.

Merges four sources into one list of gap items:
  - spec coverage scan JSON (`python -m spec_coverage scan --json`), newest scan in the data folder
  - docs/revisit.md (deferred work, never-run paths, known limits)
  - the newest failure register run (`trace --json`, `oran-soak --json`)
  - the newest doctor run (`doctor --json`)
Each item gets a tier (see catalog/gap_rules.json) and a GitHub issue link. Trend points come from every scan in the
folder. Standard library only; the only side effects are `snapshot` (appends to gaps-history.jsonl) and
`create_issues` (calls `gh`, only when asked).
"""

import json
import os
import re
import subprocess
from collections.abc import Callable
from datetime import datetime, timezone
from urllib.parse import quote

from . import dashboard as db

HERE = os.path.dirname(os.path.abspath(__file__))
RULES_PATH = os.path.join(HERE, "catalog", "gap_rules.json")
DEFAULT_REVISIT = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), "docs", "revisit.md")
ISSUES_FILE = "gap-issues.json"
HISTORY_FILE = "gaps-history.jsonl"
DEFAULT_REPO = "JSalenger/ORAN"
GAP_STATUS = ("missing", "packed_unused", "test_only")
STATUS_TEXT = {"missing": "missing", "packed_unused": "generated but never used", "test_only": "used only by tests"}
# Order protocols the way a phone attach meets them.
PROTO_ORDER = ["mac", "rrc", "ngap", "f1ap", "e1ap", "nas", "xnap", "nrppa", "revisit", "register", "doctor"]
URL_BODY_MAX = 1500


def load_rules(path: str = RULES_PATH) -> dict:
    with open(path, encoding="utf-8") as f:
        rules = json.load(f)
    for r in rules["rules"]:
        for k in ("protocol", "kind", "group", "id"):
            if k in r:
                r[k + "_rx"] = re.compile(r[k] if k in ("group", "id") else f"^({r[k]})$")
    return rules


def _tier_for(rules: dict, protocol: str, kind: str, group: str, item_id: str) -> tuple[str, str]:
    for r in rules["rules"]:
        if "protocol_rx" in r and not r["protocol_rx"].search(protocol):
            continue
        if "kind_rx" in r and not r["kind_rx"].search(kind):
            continue
        if "group_rx" in r and not r["group_rx"].search(group or ""):
            continue
        if "id_rx" in r and not r["id_rx"].search(item_id):
            continue
        return r["tier"], r.get("why", "")
    return "later", "No rule matched."


def _title(kind: str, name: str, group: str) -> str:
    return {"message": f"{name} message", "mac_ce": name, "sib": name.upper()}.get(kind, name) if kind != "ie" else f"{group} fields"


def spec_items(doc: dict, rules: dict) -> list[dict]:
    """Gap items from one scan: messages, MAC CEs and SIBs one each, IEs clustered by their parent struct."""
    seed = {}
    for c in doc.get("seed_cross_check") or []:
        for sid in c.get("scan_ids") or []:
            seed[sid] = c
    out: dict[str, dict] = {}
    for i in doc["items"]:
        st = i.get("status")
        if st not in GAP_STATUS:
            continue
        proto, kind, group = i.get("protocol", ""), i.get("kind", ""), i.get("group", "")
        key = f"{proto}/ie/{group}" if kind == "ie" else f"{proto}/{kind}/{i['id'].split('.', 1)[-1]}"
        it = out.get(key)
        if not it:
            tier, why = _tier_for(rules, proto, kind, group, i["id"])
            it = out[key] = {"id": key, "source": "spec", "protocol": proto, "kind": kind, "title": _title(kind, i.get("name", ""), group),
                             "tier": tier, "why": why, "spec": i.get("spec", ""), "counts": {}, "samples": [], "note": i.get("note", "")}
        it["counts"][st] = it["counts"].get(st, 0) + 1
        if len(it["samples"]) < 8:
            it["samples"].append(i.get("name", ""))
        c = seed.get(i["id"])
        if c:
            s = rules["seed"]
            it["tier"] = s["blocker_tier"] if c.get("seed_status") == "missing" and c.get("section") in s["blocker_sections"] else s["default_tier"]
            it["why"] = f"{s['why']} ({c.get('section')}: {c.get('need')})"
    for it in out.values():
        it["size"] = sum(it["counts"].values())
        it["status"] = max(it["counts"], key=lambda k: it["counts"][k]) if len(it["counts"]) == 1 else "mixed"
    return list(out.values())


_SECTION_KIND = (("deferred", "deferred", "lab"), ("never run", "unverified", "homelab"), ("known limits", "limit", "lab"))
_TIER_MARK = re.compile(r"<!--\s*tier:\s*(\w+)\s*-->")


def _slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:60]


def _plain(s: str) -> str:
    s = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", s)
    return re.sub(r"[*`]", "", s).strip()


def revisit_items(text: str) -> list[dict]:
    """Parses docs/revisit.md: `###` headings and `- **Lead:**` bullets are items. `<!-- tier: x -->` overrides the tier."""
    items: list[dict] = []
    kind, tier, cur = "", "lab", None

    def close():
        nonlocal cur
        if cur:
            body = "\n".join(cur["lines"])
            m = _TIER_MARK.search(body)
            if m:
                cur["tier"] = m.group(1)
            cur["detail"] = _plain(_TIER_MARK.sub("", body))
            cur["links"] = re.findall(r"\]\((https://[^)\s]+)\)", body)
            del cur["lines"]
            items.append(cur)
        cur = None

    for ln in text.splitlines():
        if ln.startswith("## "):
            close()
            h = ln[3:].lower()
            kind, tier = next(((k, t) for key, k, t in _SECTION_KIND if key in h), ("", "lab"))
        elif ln.startswith("### ") and kind:
            close()
            title = ln[4:].strip()
            cur = {"id": f"revisit/{_slug(title)}", "source": "revisit", "protocol": "revisit", "kind": kind, "title": title, "tier": tier, "why": "", "lines": []}
        elif kind and kind != "deferred" and (m := re.match(r"^- (?:\*\*(.+?):?\*\*:?\s*)?(.*)$", ln)):
            close()
            lead, rest = m.group(1), m.group(2)
            title = lead or re.split(r"(?<=[.])\s", _plain(rest), maxsplit=1)[0].rstrip(".")
            title = title[:90]
            cur = {"id": f"revisit/{_slug(title)}", "source": "revisit", "protocol": "revisit", "kind": kind, "title": title, "tier": tier, "why": "", "lines": [rest]}
        elif cur and ln.strip():
            cur["lines"].append(ln.strip().lstrip("- ").strip() if ln.startswith("  ") else ln.strip())
    close()
    seen: set[str] = set()
    for it in items:  # keep ids unique even when two bullets start the same way
        n = 2
        base = it["id"]
        while it["id"] in seen:
            it["id"], n = f"{base}-{n}", n + 1
        seen.add(it["id"])
        it["size"] = 1
    return items


def register_items(doc: dict) -> list[dict]:
    out: list[dict] = []
    if doc.get("stopped_before"):
        out.append({"id": f"register/stopped-before-{doc['stopped_before']}", "source": "register", "protocol": "register", "kind": "attach_stage",
                    "title": f"Attach stops before {doc['stopped_before']}", "tier": "blocker", "why": doc.get("hint") or "The attach tracer saw the attach end here.",
                    "detail": doc.get("hint") or ""})
    for k, v in (doc.get("signatures") or {}).items():
        if v.get("count", 0) > 0:
            out.append({"id": f"register/signature-{k}", "source": "register", "protocol": "register", "kind": "signature", "title": f"Log signature {k} seen {v['count']}x",
                        "tier": "homelab", "why": v.get("hint", ""), "detail": v.get("example", "")})
    for g in doc.get("possible_spec_gaps") or []:
        out.append({"id": f"register/spec-gap-{_slug(g)}", "source": "register", "protocol": "register", "kind": "spec_gap", "title": "Log suggests an unsupported feature",
                    "tier": "homelab", "why": "A log line says the peer or the stack does not support something.", "detail": g})
    for f in doc.get("failures") or []:
        out.append({"id": f"register/failure-{f.get('kind')}-{_slug(str(f.get('detail')))[:40]}", "source": "register", "protocol": "register", "kind": f.get("kind", "failure"),
                    "title": f"{f.get('kind')} in {f.get('component')} ({f.get('count', 1)}x)", "tier": "blocker" if f.get("kind") in ("crash", "assert") else "lab",
                    "why": "Recorded by the soak failure register.", "detail": f.get("detail", "")})
    for it in out:
        it["size"] = 1
    return out


def doctor_items(doc: dict) -> list[dict]:
    return [{"id": f"doctor/{_slug(r['name'])}", "source": "doctor", "protocol": "doctor", "kind": "check", "title": f"Setup check: {r['name']} {r['status']}",
             "tier": "blocker" if r["status"] == "FAIL" else "homelab", "why": r.get("fix") or "", "detail": r.get("msg", ""), "size": 1}
            for r in doc["results"] if r.get("status") in ("FAIL", "WARN")]


def tier_counts(items: list[dict], rules: dict) -> dict:
    c = {t["id"]: {"items": 0, "size": 0} for t in rules["tiers"]}
    for it in items:
        c[it["tier"]]["items"] += 1
        c[it["tier"]]["size"] += it.get("size", 1)
    return c


_scan_cache: dict[tuple[str, float, int], list[dict]] = {}


def _scan_items(path: str, rules: dict) -> list[dict]:
    st = os.stat(path)
    key = (path, st.st_mtime, id(rules))
    if key not in _scan_cache:
        with open(path, encoding="utf-8") as f:
            _scan_cache[key] = spec_items(json.load(f), rules)
    return _scan_cache[key]


def issue_map(data_dir: str) -> dict:
    try:
        with open(os.path.join(data_dir, ISSUES_FILE), encoding="utf-8") as f:
            m = json.load(f)
        return m if isinstance(m, dict) else {}
    except (OSError, ValueError):
        return {}


def issue_body(it: dict) -> str:
    parts = [f"Tier: **{it['tier']}**. Found by the ORAN gap tracker (`oran-homelab gaps`), id `{it['id']}`.", ""]
    if it.get("why"):
        parts += [f"Why it matters: {it['why']}", ""]
    if it.get("counts"):
        parts += ["Status: " + ", ".join(f"{n} {STATUS_TEXT.get(k, k)}" for k, n in it["counts"].items()), ""]
    if it.get("samples"):
        parts += ["Examples: " + ", ".join(f"`{s}`" for s in it["samples"]), ""]
    if it.get("detail"):
        parts += ["Detail:", "", it["detail"], ""]
    return "\n".join(parts).strip()


def issue_title(it: dict) -> str:
    return f"[gap/{it['tier']}] {it['protocol']}: {it['title']}"[:120]


def issue_link(it: dict, repo: str, mapping: dict) -> dict:
    """A linked issue if the map has one, else a prefilled 'new issue' URL (nothing is created until someone clicks Submit)."""
    v = mapping.get(it["id"])
    if v:
        url = v if isinstance(v, str) and v.startswith("https://") else f"https://github.com/{repo}/issues/{v}"
        return {"state": "linked", "url": url}
    body = issue_body(it)[:URL_BODY_MAX]
    return {"state": "none", "url": f"https://github.com/{repo}/issues/new?title={quote(issue_title(it))}&body={quote(body)}"}


def latest(runs: list[dict], kind: str) -> dict | None:
    rs = [r for r in runs if r["kind"] == kind]
    return rs[-1] if rs else None


def build(data_dir: str, revisit_path: str | None = None, repo: str = DEFAULT_REPO, rules: dict | None = None) -> dict:
    rules = rules or load_rules()
    store = db.Store(data_dir)
    runs = store.scan()
    items: list[dict] = []
    scan = latest(runs, db.SPEC)
    src: dict = {"scan": None, "revisit": None, "register": None, "doctor": None}
    if scan:
        items += _scan_items(os.path.join(store.root, *scan["id"].split("/")), rules)
        src["scan"] = {"id": scan["id"], "time": scan["time"], "label": scan["label"]}
    rp = revisit_path or DEFAULT_REVISIT
    if os.path.isfile(rp):
        with open(rp, encoding="utf-8") as f:
            ri = revisit_items(f.read())
        items += ri
        src["revisit"] = {"path": rp, "items": len(ri)}
    for kind, fn in ((db.REGISTER, register_items), (db.DOCTOR, doctor_items)):
        r = latest(runs, kind)
        if r:
            got = store.load(r["id"])
            if got:
                items += fn(got[1])
                src[kind] = {"id": r["id"], "time": r["time"]}
    mapping = issue_map(store.root)
    rank = {t["id"]: t["rank"] for t in rules["tiers"]}
    items.sort(key=lambda i: (rank[i["tier"]], PROTO_ORDER.index(i["protocol"]) if i["protocol"] in PROTO_ORDER else 99, -i.get("size", 1), i["id"]))
    for it in items:
        it["issue"] = issue_link(it, repo, mapping)
    return {"generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "repo": repo, "sources": src, "tiers": rules["tiers"],
            "tier_counts": tier_counts(items, rules), "items": items}


def trend(data_dir: str, rules: dict | None = None) -> list[dict]:
    """One point per spec scan (open gap items by tier and protocol), plus revisit/register counts from snapshots."""
    rules = rules or load_rules()
    store = db.Store(data_dir)
    pts = []
    for r in store.scan():
        if r["kind"] != db.SPEC:
            continue
        its = _scan_items(os.path.join(store.root, *r["id"].split("/")), rules)
        by_proto: dict[str, int] = {}
        for it in its:
            by_proto[it["protocol"]] = by_proto.get(it["protocol"], 0) + 1
        pts.append({"time": r["time"], "id": r["id"], "label": r["label"], "tiers": {t: v["items"] for t, v in tier_counts(its, rules).items()},
                    "gap_items": len(its), "gap_size": sum(i["size"] for i in its), "protocols": by_proto,
                    "message_implemented_pct": r["headline"].get("message_implemented_pct")})
    return pts


def history(data_dir: str) -> list[dict]:
    out = []
    try:
        with open(os.path.join(data_dir, HISTORY_FILE), encoding="utf-8") as f:
            for ln in f:
                try:
                    out.append(json.loads(ln))
                except ValueError:
                    continue
    except OSError:
        pass
    return out


def snapshot(data_dir: str, revisit_path: str | None = None) -> dict | None:
    """Appends today's totals (all sources) to gaps-history.jsonl, unless nothing changed since the last line."""
    m = build(data_dir, revisit_path)
    line = {"time": m["generated_at"], "scan": (m["sources"]["scan"] or {}).get("id"), "tiers": {t: v["items"] for t, v in m["tier_counts"].items()},
            "by_source": {s: sum(1 for i in m["items"] if i["source"] == s) for s in ("spec", "revisit", "register", "doctor")}}
    hist = history(data_dir)
    if hist and {k: v for k, v in hist[-1].items() if k != "time"} == {k: v for k, v in line.items() if k != "time"}:
        return None
    with open(os.path.join(data_dir, HISTORY_FILE), "a", encoding="utf-8") as f:
        f.write(json.dumps(line) + "\n")
    return line


def stamp(data_dir: str, revisit_path: str | None = None) -> str:
    """Changes whenever a data file or revisit.md changes; the page polls this to refresh itself."""
    sig = []
    for dirpath, dirs, files in os.walk(data_dir):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for n in sorted(files):
            if n.endswith((".json", ".jsonl")):
                try:
                    s = os.stat(os.path.join(dirpath, n))
                    sig.append(f"{n}:{s.st_mtime_ns}:{s.st_size}")
                except OSError:
                    pass
    try:
        s = os.stat(revisit_path or DEFAULT_REVISIT)
        sig.append(f"revisit:{s.st_mtime_ns}")
    except OSError:
        pass
    return str(abs(hash(tuple(sig))))


def create_issues(data_dir: str, model: dict, max_tier: str, limit: int, run: Callable[..., "subprocess.CompletedProcess"] = subprocess.run) -> list[dict]:
    """Opens GitHub issues (via the `gh` CLI) for items without one and records them in gap-issues.json. Idempotent."""
    ranks = {t["id"]: t["rank"] for t in model["tiers"]}
    mapping = issue_map(data_dir)
    made: list[dict] = []
    for it in model["items"]:
        if len(made) >= limit:
            break
        if ranks[it["tier"]] > ranks[max_tier] or it["id"] in mapping:
            continue
        r = run(["gh", "api", "-X", "POST", f"repos/{model['repo']}/issues", "-f", f"title={issue_title(it)}", "-f", f"body={issue_body(it)}", "--jq", ".html_url"],
                capture_output=True, text=True)
        url = (r.stdout or "").strip()
        if r.returncode != 0 or not url.startswith("https://"):
            made.append({"id": it["id"], "error": (r.stderr or r.stdout or "gh failed").strip()[:200]})
            break
        mapping[it["id"]] = url
        made.append({"id": it["id"], "url": url})
        with open(os.path.join(data_dir, ISSUES_FILE), "w", encoding="utf-8") as f:  # write after each so a failure keeps progress
            json.dump(mapping, f, indent=2, sort_keys=True)
    return made


def render_text(m: dict, max_tier: str, protocol: str | None, limit: int) -> str:
    ranks = {t["id"]: t["rank"] for t in m["tiers"]}
    out = []
    s = m["sources"]
    out.append("Gap tracker. Sources: " + ", ".join(f"{k}={'none' if not v else (v.get('id') or v.get('path'))}" for k, v in s.items()))
    out.append("")
    for t in m["tiers"]:
        c = m["tier_counts"][t["id"]]
        out.append(f"{t['id']:<8} {c['items']:>5} items  {t['title']}")
    for t in m["tiers"]:
        if ranks[t["id"]] > ranks[max_tier]:
            continue
        its = [i for i in m["items"] if i["tier"] == t["id"] and (not protocol or i["protocol"] == protocol)]
        if not its:
            continue
        out += ["", f"== {t['id']}: {t['title']} ({len(its)}) =="]
        proto = None
        for n, i in enumerate(its):
            if n >= limit:
                out.append(f"  ... {len(its) - limit} more (raise --limit, or use the dashboard)")
                break
            if i["protocol"] != proto:
                proto = i["protocol"]
                out.append(f"  [{proto}]")
            cnt = f" ({i['size']} fields)" if i["kind"] == "ie" else ""
            mark = "issue " + i["issue"]["url"] if i["issue"]["state"] == "linked" else "no issue yet"
            out.append(f"    - {i['title']}{cnt}  [{mark}]")
            if i.get("why"):
                out.append(f"        {i['why']}")
    return "\n".join(out)
