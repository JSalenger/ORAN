"""Diagnostics dashboard: serves a folder of tool JSON outputs as a small local web page.

Reads three kinds of file (detected from content, so file names do not matter):
  - spec coverage     `python -m spec_coverage scan --json`   (keys: source, items, summary)
  - failure register  `oran-homelab trace --json`, `oran-soak --json`, fuzz importer output (keys: stages / signatures / failures)
  - doctor            `oran-homelab doctor --json`            (key: kind == "doctor")
  - attach ladder     `oran-homelab ladder --json`            (key: kind == "attach_ladder")
  - bench test        a manual phone test (key: kind == "bench_test"), recorded from the page or `oran-homelab bench`
Standard library only. Binds to 127.0.0.1 unless told otherwise. The folder is only read, except that bench records are
written to its `bench/` subfolder.
"""

import json
import os
import re
import sys
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import history
from . import panels as pn

SPEC, REGISTER, DOCTOR, BENCH, LADDER = "spec_coverage", "failure_register", "doctor", history.BENCH, "attach_ladder"
MAX_FILE_BYTES = 64 * 1024 * 1024
STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dashboard_static")
# Statuses that count as "the stack has this feature", used for coverage percentages.
HAVE = ("implemented",)


def classify(doc) -> str | None:
    if not isinstance(doc, dict):
        return None
    if doc.get("kind") == BENCH and isinstance(doc.get("phone_model"), str):
        return BENCH
    if doc.get("kind") == LADDER and isinstance(doc.get("ues"), list):
        return LADDER
    if doc.get("kind") == DOCTOR and isinstance(doc.get("results"), list):
        return DOCTOR
    if isinstance(doc.get("items"), list) and isinstance(doc.get("source"), dict):
        return SPEC
    if isinstance(doc.get("stages"), list) or isinstance(doc.get("signatures"), dict) or isinstance(doc.get("failures"), list):
        return REGISTER
    return None


def _iso(ts: float) -> str:
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _doc_time(kind: str, doc: dict, mtime: float) -> str:
    t = doc.get("source", {}).get("date") if kind == SPEC else doc.get("generated_at")
    return t if isinstance(t, str) and t else _iso(mtime)


def _generic_time(doc) -> str | None:
    if not isinstance(doc, dict):
        return None
    src = doc.get("source")
    for t in (doc.get("generated_at"), doc.get("time"), src.get("date") if isinstance(src, dict) else None):
        if isinstance(t, str) and t:
            return t
    return None


def spec_rows(doc: dict) -> list[dict]:
    """Per protocol/kind coverage rows, recomputed from items when the summary is absent."""
    summ = doc.get("summary")
    if not isinstance(summ, dict):
        summ = {}
        for i in doc["items"]:
            row = summ.setdefault(f"{i.get('protocol')}/{i.get('kind')}", {"total": 0})
            row["total"] += 1
            row[i.get("status")] = row.get(i.get("status"), 0) + 1
    rows = []
    for key, r in summ.items():
        proto, _, kind = key.partition("/")
        scoped = r.get("total", 0) - r.get("out_of_scope", 0)
        have = sum(r.get(s, 0) for s in HAVE)
        rows.append({"protocol": proto, "kind": kind, "total": r.get("total", 0), "scoped": scoped,
                     "counts": {k: v for k, v in r.items() if k != "total"},
                     "implemented_pct": round(100 * have / scoped, 1) if scoped else None})
    return rows


def headline(kind: str, doc: dict) -> dict:
    if kind == SPEC:
        rows = [r for r in spec_rows(doc) if r["kind"] == "message"]
        tot, have = sum(r["scoped"] for r in rows), sum(r["counts"].get("implemented", 0) for r in rows)
        return {"message_implemented_pct": round(100 * have / tot, 1) if tot else None, "items": len(doc["items"])}
    if kind == BENCH:
        return {"phone_model": doc.get("phone_model"), "result": doc.get("result")}
    if kind == LADDER:
        s = doc.get("summary") or {}
        return {"ues": s.get("ues", 0), "complete": s.get("complete", 0), "failed": s.get("failed", 0)}
    if kind == DOCTOR:
        n = {s: sum(r.get("status") == s for r in doc["results"]) for s in ("PASS", "WARN", "FAIL")}
        return {"pass": n["PASS"], "warn": n["WARN"], "fail": n["FAIL"]}
    stages = doc.get("stages") or []
    return {"stages_reached": sum(1 for s in stages if s.get("reached")), "stages_total": len(stages),
            "complete": doc.get("complete"), "stopped_before": doc.get("stopped_before") or None,
            "signature_hits": sum(e.get("count", 0) for e in (doc.get("signatures") or {}).values()),
            "failures": sum(f.get("count", 1) for f in doc.get("failures") or []),
            "spec_gaps": len(doc.get("possible_spec_gaps") or [])}


class Store:
    """Folder of JSON runs. Re-scans on every call (a handful of files; keeps `watch`-style workflows simple)."""

    def __init__(self, root: str):
        self.root = os.path.abspath(root)
        self._cache: dict = {}

    def scan(self) -> list[dict]:
        return [r for r, _ in self.scan_docs()]

    def _walk(self):
        for dirpath, dirs, files in os.walk(self.root):
            dirs[:] = sorted(d for d in dirs if not d.startswith("."))
            for name in sorted(files):
                if not name.endswith(".json") or name.endswith(".panel.json"):
                    continue
                path = os.path.join(dirpath, name)
                try:
                    st = os.stat(path)
                    if st.st_size > MAX_FILE_BYTES:
                        continue
                    with open(path, encoding="utf-8") as f:
                        yield path, st, json.load(f)
                except (OSError, ValueError):
                    continue

    def scan_docs(self) -> list[tuple[dict, dict]]:
        runs = []
        for path, st, doc in self._walk():
            kind = classify(doc)
            if kind:
                runs.append(({"id": os.path.relpath(path, self.root).replace(os.sep, "/"), "kind": kind,
                              "time": _doc_time(kind, doc, st.st_mtime), "headline": headline(kind, doc),
                              "label": doc.get("label") or (doc.get("source", {}).get("branch") if kind == SPEC else "") or ""}, doc))
        runs.sort(key=lambda rd: (rd[0]["time"], rd[0]["id"]))
        return runs

    def documents(self) -> list[pn.Run]:
        """Every JSON document in the folder (not only the three classic kinds), oldest first, for the panels."""
        runs, seen = [], set()
        for dirpath, dirs, files in os.walk(self.root):
            dirs[:] = sorted(d for d in dirs if not d.startswith("."))
            for name in sorted(files):
                if not name.endswith(".json") or name.endswith(".panel.json"):
                    continue
                path = os.path.join(dirpath, name)
                try:
                    st = os.stat(path)
                    if st.st_size > MAX_FILE_BYTES:
                        continue
                    key = (path, st.st_mtime_ns, st.st_size)
                    if key not in self._cache:
                        with open(path, encoding="utf-8") as f:
                            self._cache[key] = json.load(f)
                    doc = self._cache[key]
                    seen.add(key)
                except (OSError, ValueError):
                    continue
                t = _generic_time(doc)
                runs.append(pn.Run(os.path.relpath(path, self.root).replace(os.sep, "/"), t if isinstance(t, str) and t else _iso(st.st_mtime), doc, path))
        self._cache = {k: v for k, v in self._cache.items() if k in seen}  # forget superseded versions of files
        runs.sort(key=lambda r: (r.time, r.id))
        return runs

    def context(self) -> pn.Context:
        return pn.Context(self.root, self.documents())

    def of_kind(self, kind: str) -> list[tuple[dict, dict]]:
        return [rd for rd in self.scan_docs() if rd[0]["kind"] == kind]

    def load(self, run_id: str) -> tuple[str, dict] | None:
        # Only ids that the scan produced are accepted, so a request can never name an arbitrary path.
        match = next((r for r in self.scan() if r["id"] == run_id), None)
        if not match:
            return None
        with open(os.path.join(self.root, *run_id.split("/")), encoding="utf-8") as f:
            return match["kind"], json.load(f)


def detail(kind: str, doc: dict) -> dict:
    """What the page needs to draw one run (spec items trimmed to the ones that are not implemented)."""
    if kind == SPEC:
        gaps = [{k: i.get(k) for k in ("id", "protocol", "kind", "group", "name", "status", "note")}
                for i in doc["items"] if i.get("status") not in HAVE + ("out_of_scope",)]
        return {"kind": kind, "source": doc.get("source", {}), "rows": spec_rows(doc), "gaps": gaps,
                "cross_check": doc.get("seed_cross_check") or []}
    if kind == DOCTOR:
        return {"kind": kind, "results": doc["results"]}
    if kind == BENCH:
        return {"kind": kind, **{k: doc.get(k) for k in ("phone_model", "result", "notes", "commit", "band", "radio", "generated_at")}}
    if kind == LADDER:  # events stay server side: the page shows each UE as an SVG from /api/ladder.svg
        return {"kind": kind, "summary": doc.get("summary") or {}, "sources": doc.get("sources") or {}, "setup_failures": doc.get("setup_failures") or [],
                "clock_offset_s": doc.get("clock_offset_s"),
                "ues": [{k: u.get(k) for k in ("index", "name", "ids", "outcome", "why", "evidence", "stages", "messages", "duration_s", "linked_by")} for u in doc["ues"]]}
    sigs = [{"id": k, "count": v.get("count", 0), "hint": v.get("hint", ""), "example": v.get("example", "")}
            for k, v in (doc.get("signatures") or {}).items()]
    sigs.sort(key=lambda s: -s["count"])
    return {"kind": kind, "headline": headline(kind, doc), "stages": doc.get("stages") or [], "stopped_before": doc.get("stopped_before"),
            "hint": doc.get("hint"), "signatures": sigs, "failures": sorted(doc.get("failures") or [], key=lambda f: -f.get("count", 1)),
            "spec_gaps": doc.get("possible_spec_gaps") or [], "recent_errors": doc.get("recent_errors") or [], "soak": doc.get("soak")}


def _fkey(f: dict) -> str:
    return f"{f.get('kind')}|{f.get('component')}|{f.get('detail')}"


def diff(kind: str, a: dict, b: dict) -> dict:
    """Changes going from run `a` (older) to run `b` (newer)."""
    if kind == SPEC:
        ia, ib = {i["id"]: i for i in a["items"]}, {i["id"]: i for i in b["items"]}
        changed = [{"id": k, "name": ib[k].get("name"), "protocol": ib[k].get("protocol"), "from": ia[k].get("status"), "to": ib[k].get("status")}
                   for k in ib if k in ia and ia[k].get("status") != ib[k].get("status")]
        ra = {(r["protocol"], r["kind"]): r for r in spec_rows(a)}
        rows = []
        for r in spec_rows(b):
            old = ra.get((r["protocol"], r["kind"]))
            pa = old["implemented_pct"] if old else None
            rows.append({"protocol": r["protocol"], "kind": r["kind"], "before": pa, "after": r["implemented_pct"],
                         "delta": round(r["implemented_pct"] - pa, 1) if pa is not None and r["implemented_pct"] is not None else None})
        return {"kind": kind, "status_changes": changed, "added": [{"id": k, "name": ib[k].get("name"), "status": ib[k].get("status")} for k in ib if k not in ia],
                "removed": [{"id": k, "name": ia[k].get("name")} for k in ia if k not in ib], "rows": rows}
    if kind == BENCH:
        return {"kind": kind, "changed": [{"field": k, "from": a.get(k), "to": b.get(k)} for k in ("phone_model", "result", "commit", "notes") if a.get(k) != b.get(k)]}
    if kind == DOCTOR:
        ra, rb = {r["name"]: r for r in a["results"]}, {r["name"]: r for r in b["results"]}
        return {"kind": kind,
                "changed": [{"name": n, "from": ra[n].get("status"), "to": rb[n].get("status"), "msg": rb[n].get("msg", "")}
                            for n in rb if n in ra and ra[n].get("status") != rb[n].get("status")],
                "added": [{"name": n, "status": rb[n].get("status"), "msg": rb[n].get("msg", "")} for n in rb if n not in ra],
                "removed": [{"name": n, "status": ra[n].get("status")} for n in ra if n not in rb]}
    sa, sb = a.get("signatures") or {}, b.get("signatures") or {}
    fa, fb = {_fkey(f): f for f in a.get("failures") or []}, {_fkey(f): f for f in b.get("failures") or []}

    def fshape(f): return {"kind": f.get("kind"), "component": f.get("component"), "detail": f.get("detail"), "count": f.get("count", 1)}
    stage_a = {s["id"]: s.get("reached") for s in a.get("stages") or []}
    stages = [{"id": s["id"], "title": s.get("title", s["id"]), "from": stage_a.get(s["id"]), "to": s.get("reached")}
              for s in b.get("stages") or [] if s["id"] in stage_a and stage_a[s["id"]] != s.get("reached")]
    sig = [{"id": k, "from": sa.get(k, {}).get("count", 0), "to": sb.get(k, {}).get("count", 0), "example": (sb.get(k) or sa.get(k) or {}).get("example", "")}
           for k in sorted(set(sa) | set(sb)) if sa.get(k, {}).get("count", 0) != sb.get(k, {}).get("count", 0)]
    ga, gb = set(a.get("possible_spec_gaps") or []), set(b.get("possible_spec_gaps") or [])
    return {"kind": kind, "stage_changes": stages, "stopped_before": {"from": a.get("stopped_before") or None, "to": b.get("stopped_before") or None},
            "signature_changes": sig,
            "failures_new": [fshape(fb[k]) for k in fb if k not in fa], "failures_resolved": [fshape(fa[k]) for k in fa if k not in fb],
            "failures_count_changed": [{**fshape(fb[k]), "from": fa[k].get("count", 1)} for k in fb if k in fa and fa[k].get("count", 1) != fb[k].get("count", 1)],
            "spec_gaps_new": sorted(gb - ga), "spec_gaps_resolved": sorted(ga - gb), "headline": {"from": headline(kind, a), "to": headline(kind, b)}}


def trend(store: Store, kind: str) -> list[dict]:
    """One point per run of this kind, oldest first, for the time-series charts."""
    return [{"id": r["id"], "time": r["time"], **r["headline"]} for r in store.scan() if r["kind"] == kind]


_RUN_ID = re.compile(r"^[\w.\- /]+\.json$")


def make_handler(store: Store, plugin_dirs: list[str] | None = None, routes=(), revisit: str | None = None, repo: str | None = None):
    plugin_dirs = plugin_dirs or []

    class Handler(BaseHTTPRequestHandler):
        server_version = "oran-dashboard"

        def _send(self, code: int, body: bytes, ctype: str):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, obj, code=200):
            self._send(code, json.dumps(obj).encode(), "application/json")

        def do_GET(self):
            url = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            if url.path in ("/", "/index.html"):
                with open(os.path.join(STATIC_DIR, "index.html"), "rb") as f:
                    return self._send(200, f.read(), "text/html; charset=utf-8")
            if url.path.startswith("/static/"):
                name = url.path[len("/static/"):]
                ctype = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}.get(os.path.splitext(name)[1])
                path = os.path.join(STATIC_DIR, name)
                if ctype and re.fullmatch(r"[\w.\-]+", name) and os.path.isfile(path):
                    with open(path, "rb") as f:
                        return self._send(200, f.read(), ctype)
                return self._json({"error": "not found"}, 404)
            # Panels are re-discovered on every request, so a dropped-in plugin shows up on reload.
            if url.path == "/api/overview":
                return self._json(pn.build_registry(store.root, plugin_dirs).overview(store.context()))
            if url.path == "/api/panel":
                reg = pn.build_registry(store.root, plugin_dirs)
                if not reg.get(q.get("id", "")):
                    return self._json({"error": "unknown panel"}, 404)
                return self._json(next(p for p in reg.evaluate(store.context(), with_view=q["id"]) if p["id"] == q["id"]))
            if url.path == "/api/panel-schema":
                return self._json(pn.load_schema())
            if url.path == "/api/runs":
                return self._json({"root": store.root, "runs": store.scan()})
            if url.path == "/api/run":
                got = store.load(q.get("id", "")) if _RUN_ID.match(q.get("id", "")) else None
                return self._json({"id": q["id"], **detail(*got)}) if got else self._json({"error": "unknown run"}, 404)
            if url.path == "/api/ladder.svg":
                got = store.load(q.get("id", "")) if _RUN_ID.match(q.get("id", "")) else None
                ue = next((u for u in got[1].get("ues", []) if str(u.get("index")) == q.get("ue")), None) if got and got[0] == LADDER else None
                if not ue:
                    return self._json({"error": "unknown run or UE"}, 404)
                from .ladder_svg import render_ue
                return self._send(200, render_ue(got[1], ue).encode(), "image/svg+xml")
            if url.path == "/api/diff":
                ga = store.load(q.get("a", "")) if _RUN_ID.match(q.get("a", "")) else None
                gb = store.load(q.get("b", "")) if _RUN_ID.match(q.get("b", "")) else None
                if not ga or not gb:
                    return self._json({"error": "unknown run"}, 404)
                if ga[0] != gb[0]:
                    return self._json({"error": f"cannot compare a {ga[0]} run with a {gb[0]} run"}, 400)
                return self._json({"a": q["a"], "b": q["b"], **diff(ga[0], ga[1], gb[1])})
            if url.path == "/gaps":
                with open(os.path.join(STATIC_DIR, "gaps.html"), "rb") as f:
                    return self._send(200, f.read(), "text/html; charset=utf-8")
            if url.path in ("/api/gaps", "/api/gaps/trend", "/api/stamp"):
                from . import gaps  # imported here because gaps imports this module
                if url.path == "/api/stamp":
                    return self._json({"stamp": gaps.stamp(store.root, revisit)})
                if url.path == "/api/gaps/trend":
                    return self._json({"points": gaps.trend(store.root), "history": gaps.history(store.root)})
                return self._json(gaps.build(store.root, revisit, repo or gaps.DEFAULT_REPO))
            if url.path == "/api/hardware":
                return self._json(history.hardware(store.of_kind(DOCTOR)))
            if url.path == "/api/tests":
                return self._json({"suites": history.suites(store.of_kind(REGISTER)), **{"bench": history.bench(store.of_kind(BENCH))}})
            if url.path == "/api/trend":
                return self._json({"points": trend(store, q.get("kind", ""))})
            for panel in routes:  # extra pages (e.g. the live gNB view) plug in here
                got = panel.handle(url.path, q)
                if got:
                    return self._send(*got)
            self._json({"error": "not found"}, 404)

        def do_POST(self):
            if urlparse(self.path).path != "/api/bench":
                return self._json({"error": "not found"}, 404)
            # A page on another site must not be able to write records: require JSON (forces a CORS preflight that
            # we never answer) and an Origin, when sent, that is this server itself (also defeats DNS rebinding).
            origin, host = self.headers.get("Origin"), self.headers.get("Host", "")
            if origin and origin != f"http://{host}":
                return self._json({"error": "cross-origin request refused"}, 403)
            if self.headers.get("Content-Type", "").split(";")[0].strip() != "application/json":
                return self._json({"error": "send application/json"}, 415)
            try:
                n = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                n = -1
            if not 0 < n <= 32 * 1024:
                return self._json({"error": "body must be 1 byte to 32 KB"}, 413)
            try:
                rid = history.record_bench(store.root, json.loads(self.rfile.read(n)))
            except (ValueError, history.BenchError) as e:
                return self._json({"error": str(e)}, 400)
            except OSError as e:
                return self._json({"error": f"could not write the record: {e.strerror}"}, 500)
            self._json({"id": rid}, 201)

        def log_message(self, fmt, *args):  # quiet by default
            pass

    return Handler


def make_server(root: str, host: str = "127.0.0.1", port: int = 8765, plugin_dirs: list[str] | None = None, routes=(), revisit: str | None = None, repo: str | None = None) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), make_handler(Store(root), plugin_dirs, routes, revisit, repo))


def serve(root: str, host: str, port: int, plugin_dirs: list[str] | None = None, routes=(), revisit: str | None = None, repo: str | None = None) -> int:
    if not os.path.isdir(root):
        print(f"{root} is not a folder. Put tool JSON outputs there (trace --json, doctor --json, spec_coverage scan --json, oran-soak --json).", file=sys.stderr)
        return 2
    srv = make_server(root, host, port, plugin_dirs, routes, revisit, repo)
    shown = f"http://{host}:{srv.server_address[1]}/"
    n = len(Store(root).scan())
    print(f"Dashboard on {shown} reading {n} run(s) from {os.path.abspath(root)} (Ctrl-C to stop).")
    if host not in ("127.0.0.1", "localhost", "::1"):
        print("Warning: listening beyond this machine. The dashboard has no login and shows log lines, so only do this on a trusted network.", file=sys.stderr)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
    return 0


def serve_in_thread(root: str, routes=(), revisit: str | None = None) -> tuple[ThreadingHTTPServer, threading.Thread]:
    srv = make_server(root, port=0, routes=routes, revisit=revisit)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, t
