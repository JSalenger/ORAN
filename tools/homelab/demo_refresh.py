"""Regenerates tools/homelab/oran_homelab/demo_data/ for `oran-homelab dashboard --demo` and `--snapshot`.

Developer tool, not shipped in the package. Run from the repo root after the inputs change:

    python3 tools/homelab/demo_refresh.py --spec docs/spec-coverage/ocudu-dev.json

Inputs: the recorded CI attach logs in tools/homelab/tests/fixtures/, the spec coverage JSON, and a run of the
oran-soak mock backend (a simulated RAN, so it exercises the harness, not the gNB). The hand-written
`progress.json` next to the outputs (what landed, what works, what is unproven) is not touched.
"""

import argparse
import json
import os
import re
import shutil
import sys
import time
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
OUT = os.path.join(HERE, "oran_homelab", "demo_data")
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools", "soak"))

from oran_homelab import trace  # noqa: E402

GNB_TS = re.compile(r"^(\d{4})-(\d\d)-(\d\d)T(\d\d):(\d\d):(\d\d\.\d+) \[(\S+)\s*\] \[(\w)\] (.*)$")
CORE_TS = re.compile(r"^(\d\d)/(\d\d) (\d\d):(\d\d):(\d\d\.\d+): \[(\w+)\] (\w+): (.*?)(?: \(\.\./src/\S+\))?$")
RRC = re.compile(r"(?:CCCH|DCCH) (UL|DL) (\w+)")
NGAP = re.compile(r"\b(Tx|Rx) PDU[^:]*: (\w+)$")
GAP_CAP_S = 1.0  # idle stretches longer than this are shortened in the replay


def _secs(h: str, m: str, s: str) -> float:
    return int(h) * 3600 + int(m) * 60 + float(s)


def attach_recording(gnb_log: str | None = None, core_log: str | None = None, recorded_on: str | None = None) -> dict:
    fx = os.path.join(ROOT, "tools", "homelab", "tests", "fixtures")
    gnb_log = gnb_log or os.path.join(fx, "gnb_attach_ok.log")
    core_log = core_log or os.path.join(fx, "core_attach_ok.log")
    ev = []
    with open(gnb_log, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = GNB_TS.match(line.rstrip("\n"))
            if m:
                y, mo, d, h, mi, s, comp, lvl, msg = m.groups()
                ev.append({"t": _secs(h, mi, s), "src": "gnb", "comp": comp.strip(), "lvl": lvl, "msg": msg, "raw": line.rstrip("\n")})
    with open(core_log, encoding="utf-8", errors="replace") as f:
        for line in f:
            m = CORE_TS.match(line.rstrip("\n"))
            if m:
                mo, d, h, mi, s, comp, lvl, msg = m.groups()
                ev.append({"t": _secs(h, mi, s), "src": "core", "comp": comp, "lvl": {"INFO": "I", "WARNING": "W", "ERROR": "E"}.get(lvl, "I"), "msg": msg, "raw": line.rstrip("\n")})
    ev.sort(key=lambda e: e["t"])
    t0 = ev[0]["t"]
    out, clock, prev, seen = [], 0.0, t0, set()
    gnb_lines: list[str] = []
    for e in ev:
        gap = e["t"] - prev
        clock += min(gap, GAP_CAP_S)
        prev = e["t"]
        arrow = None
        if e["src"] == "gnb":
            gnb_lines.append(e["raw"])
            if e["comp"] == "RRC" and (m := RRC.search(e["msg"])):
                arrow = {"from": "UE" if m.group(1) == "UL" else "gNB", "to": "gNB" if m.group(1) == "UL" else "UE", "label": m.group(2)}
            elif e["comp"] == "NGAP" and (m := NGAP.search(e["msg"])):
                arrow = {"from": "gNB" if m.group(1) == "Tx" else "AMF", "to": "AMF" if m.group(1) == "Tx" else "gNB", "label": m.group(2)}
        rep = trace.analyse(gnb_lines)
        new = [sid for sid, _, ok in rep.stages if ok and sid not in seen]
        seen.update(new)
        item = {"t": round(clock, 3), "src": e["src"], "comp": e["comp"], "lvl": e["lvl"], "msg": e["msg"][:220], "stages": new}
        if arrow:
            item["arrow"] = arrow
        if gap > GAP_CAP_S:
            item["skipped_s"] = round(gap - GAP_CAP_S, 1)
        out.append(item)
    final = trace.analyse(gnb_lines)
    return {"events": out, "duration_s": round(clock, 2), "stages": [{"id": s, "title": t} for s, t, _ in final.stages],
            "complete": final.complete, "recorded_on": recorded_on or "GitHub Actions runner, 2026-12-19, OCUDU gnb + Open5GS + srsUE over ZMQ (no radio)"}


def soak_recording(ues: int = 6, duration: float = 600.0, seed: int = 1) -> dict:
    import tomllib

    from oran_soak import backends, runner

    with open(os.path.join(ROOT, "tools", "soak", "scenarios", "mock.toml"), "rb") as f:
        sc = tomllib.load(f)
    scale = 2000.0
    be = backends.MockBackend(sc)
    log: list[dict] = []
    t0 = [0.0]
    orig_a, orig_d = be.ue_attach, be.ue_detach

    def stamp(kind, fn):
        def wrapped(ue):
            ok, why = fn(ue)
            log.append({"t": round((time.time() - t0[0]) * scale, 1), "ue": ue, "kind": kind, "ok": bool(ok), "why": why})
            return ok, why
        return wrapped

    be.ue_attach, be.ue_detach = stamp("attach", orig_a), stamp("detach", orig_d)  # type: ignore[method-assign]
    t0[0] = time.time()
    reg, lines = runner.run(be, ues, duration, seed, 10, scale, False, log=lambda *_: None, **sc.get("churn", {}))
    d = reg.to_dict(lines)
    return {"backend": "mock backend", "ues": ues, "duration_s": duration, "seed": seed, "summary": d["soak"],
            "events": [e for e in log if e["t"] <= duration], "failures": d["failures"],
            "throughput": [{"t": round(t, 1), "mbps": m} for t, m in reg.mbps_samples]}


def spec_summary(path: str) -> dict:
    with open(path, encoding="utf-8") as f:
        doc = json.load(f)
    rows = []
    for key, r in doc["summary"].items():
        proto, _, kind = key.partition("/")
        scoped = r["total"] - r.get("out_of_scope", 0)
        rows.append({"protocol": proto, "kind": kind, "total": r["total"], "scoped": scoped, "counts": {k: v for k, v in r.items() if k != "total"},
                     "pct": round(100 * r.get("implemented", 0) / scoped, 1) if scoped else None})
    keep = {"message", "sib", "mac_ce"}
    gaps = [{k: i.get(k) for k in ("id", "protocol", "spec", "kind", "group", "name", "status", "note")}
            for i in doc["items"] if i["kind"] in keep and i["status"] not in ("implemented", "out_of_scope")]
    gaps.sort(key=lambda g: (g["status"] != "missing", g["protocol"], g["name"]))
    return {"source": doc["source"], "files_scanned": doc.get("files_scanned"), "rows": rows, "gaps": gaps,
            "cross_check": {"agree": sum(c.get("verdict") == "agree" for c in doc.get("seed_cross_check", [])),
                            "total": len(doc.get("seed_cross_check", []))}}


def run_docs(spec_path: str, soak: dict) -> dict:
    """Documents in the dashboard's data-folder format (kind, generated_at, label), for `dashboard --demo`."""
    with open(os.path.join(ROOT, "tools", "homelab", "tests", "fixtures", "gnb_attach_ok.log"), encoding="utf-8") as f:
        rep = json.loads(trace.to_json(trace.analyse(f.read().splitlines())))
    rep.update(kind="attach_trace", generated_at="2026-12-19T06:52:21Z", label="CI simulated attach (ZMQ, srsUE + Open5GS)")
    with open(spec_path, encoding="utf-8") as f:
        spec = json.load(f)
    keep = {"message", "sib", "mac_ce"}
    spec["items"] = [i for i in spec["items"] if i["kind"] in keep]  # the 6.7 MB IE list is left out of the demo
    spec.update(kind="spec_coverage", generated_at=spec["source"]["date"], label="OCUDU dev (messages, SIBs, MAC CEs only)")
    reg = {"kind": "soak_register", "generated_at": "2026-12-19T19:05:00Z", "label": "mock soak, simulated RAN", "complete": True, "stages": [],
           "signatures": {}, "failures": soak["failures"], "soak": soak["summary"]}
    return {"runs/attach-trace.json": rep, "runs/spec-coverage.json": spec, "fixtures/soak-mock.json": reg}


def sample_history() -> dict:
    """The week of dashboard history from tests/fixtures/dashboard. Attach runs are real tracer output; the rest is invented."""
    base = os.path.join(ROOT, "tools", "homelab", "tests", "fixtures", "dashboard")
    out = {}
    for sub in sorted(os.listdir(base)):
        for name in sorted(os.listdir(os.path.join(base, sub))):
            with open(os.path.join(base, sub, name), encoding="utf-8") as f:
                doc = json.load(f)
            real = sub == "attach"
            doc["label"] = (doc.get("label") or name[:-5]) + (" (real tracer output on recorded logs)" if real else " (INVENTED sample data)")
            out[f"fixtures/sample/{sub}/{name}"] = doc
    return out


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--spec", default=os.path.join(ROOT, "docs", "spec-coverage", "ocudu-dev.json"))
    p.add_argument("--attach-gnb-log", help="replay this gnb.log (from a CI attach run) instead of the committed fixture")
    p.add_argument("--attach-core-log", help="core.log to go with --attach-gnb-log")
    p.add_argument("--attach-note", help="'recorded on' text for the replayed attach, e.g. the CI run and date")
    a = p.parse_args()
    if bool(a.attach_gnb_log) != bool(a.attach_core_log):
        p.error("--attach-gnb-log and --attach-core-log go together")
    os.makedirs(OUT, exist_ok=True)
    soak = soak_recording()
    for d in ("runs", "fixtures"):
        shutil.rmtree(os.path.join(OUT, d), ignore_errors=True)
    for name, doc in {**run_docs(a.spec, soak), **sample_history()}.items():
        os.makedirs(os.path.dirname(os.path.join(OUT, name)), exist_ok=True)
        with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
            json.dump(doc, f, separators=(",", ":"))
    for name, doc in (("attach.json", attach_recording(a.attach_gnb_log, a.attach_core_log, a.attach_note)), ("soak.json", soak), ("spec.json", spec_summary(a.spec))):
        with open(os.path.join(OUT, name), "w", encoding="utf-8") as f:
            json.dump(doc, f, separators=(",", ":"))
        print(f"wrote {name} ({os.path.getsize(os.path.join(OUT, name))} bytes)")
    print("generated", datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
