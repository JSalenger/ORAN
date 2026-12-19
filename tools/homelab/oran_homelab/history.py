"""Dashboard panels built from stored runs: hardware/environment health and test history.

Everything here is a pure function over (run, doc) pairs that `dashboard.Store` produces, so it is testable without a server.

Test runs are grouped into suites. A register file may carry `suite` ("ci_attach", "soak" or "fuzz"); without it the suite is
guessed from the content (a `soak` block means soak, stages without one mean the attach tracer, failures only means fuzz).
`commit` (a git sha) is optional and is what regression flags use to say which commits a change happened between.
"""

import json
import os
import re
from datetime import datetime, timezone

BENCH = "bench_test"
BENCH_RESULTS = ("pass", "partial", "fail")
_RANK = {"fail": 0, "partial": 1, "pass": 2}
SUITES = {"ci_attach": "CI attach (simulated phone)", "soak": "Soak runs", "fuzz": "Fuzz results"}

# Doctor check name -> panel group. Anything unknown lands in "other" so a new check is never hidden.
HW_GROUPS = [
    ("sdr", "SDR (B210 / SoapySDR)", ("UHD", "UHD images", "B210 on USB", "udev rules", "SoapySDR", "SoapySDR support", "SoapySDR device", "Gain")),
    ("clock", "Clock and GPSDO lock", ("GPSDO", "Clock lock", "Clock")),
    ("host", "Host CPU and timing", ("CPU governor", "Clock sync")),
    ("core", "Open5GS core", ("Open5GS", "Open5GS services", "PLMN/TAC match")),
    ("nat", "Network and NAT", ("IP forwarding", "NAT", "NAT at boot", "ogstun")),
    ("config", "Config and site", ("homelab.toml", "Frequency", "gNB config check", "Authorisation")),
]
_SEVERITY = {"FAIL": 3, "WARN": 2, "PASS": 1, "INFO": 0}
HISTORY_LEN = 30


def _group_of(name: str) -> str:
    if name.endswith(" range"):  # "<device title> range", the radio's frequency limits
        return "sdr"
    for gid, _, names in HW_GROUPS:
        if name in names:
            return gid
    return "other"


def hardware(doctor_runs: list[tuple[dict, dict]]) -> dict:
    """`doctor_runs` oldest first. Returns per-group status, per-check history and what changed since the previous run."""
    if not doctor_runs:
        return {"runs": 0, "groups": [], "latest": None, "changes": []}
    latest_run, latest = doctor_runs[-1]
    hist: dict[str, list[tuple[str, str]]] = {}
    for run, doc in doctor_runs:
        for r in doc["results"]:
            hist.setdefault(r.get("name", "?"), []).append((run["time"], r.get("status", "INFO")))
    groups: dict[str, list[dict]] = {}
    for r in latest["results"]:
        name = r.get("name", "?")
        h = hist[name]
        statuses = [s for _, s in h]
        n_changes = sum(1 for a, b in zip(statuses, statuses[1:]) if a != b)
        since = h[-1][0]
        for t, s in reversed(h):
            if s != r.get("status"):
                break
            since = t
        last_pass = next((t for t, s in reversed(h) if s == "PASS"), None)
        groups.setdefault(_group_of(name), []).append({
            "name": name, "status": r.get("status"), "msg": r.get("msg", ""), "fix": r.get("fix", ""),
            "history": statuses[-HISTORY_LEN:], "same_since": since, "last_pass": last_pass,
            # Flapping: changed state at least 3 times within the visible history. Usually a loose cable or a USB link renegotiating.
            "flapping": sum(1 for a, b in zip(statuses[-HISTORY_LEN:], statuses[-HISTORY_LEN:][1:]) if a != b) >= 3,
            "changes": n_changes})
    out = []
    titles = {gid: title for gid, title, _ in HW_GROUPS} | {"other": "Other checks"}
    for gid in [g for g, _, _ in HW_GROUPS] + ["other"]:
        checks = groups.get(gid)
        if not checks:
            continue
        worst = max(checks, key=lambda c: _SEVERITY.get(c["status"], 0))["status"]
        out.append({"id": gid, "title": titles[gid], "status": worst, "checks": checks})
    changes = []
    if len(doctor_runs) >= 2:
        prev = {r["name"]: r for r in doctor_runs[-2][1]["results"]}
        for r in latest["results"]:
            p = prev.get(r["name"])
            if p and p.get("status") != r.get("status"):
                worse = _SEVERITY.get(r.get("status"), 0) > _SEVERITY.get(p.get("status"), 0)
                changes.append({"name": r["name"], "from": p.get("status"), "to": r.get("status"), "worse": worse, "msg": r.get("msg", "")})
    return {"runs": len(doctor_runs), "latest": {"id": latest_run["id"], "time": latest_run["time"]}, "groups": out, "changes": changes,
            "history_len": HISTORY_LEN}


def suite_of(doc: dict) -> str:
    s = doc.get("suite")
    if s in SUITES:
        return s
    if isinstance(doc.get("soak"), dict):
        return "soak"
    if doc.get("stages"):
        return "ci_attach"
    return "fuzz"


def _failure_keys(doc: dict) -> set[str]:
    keys = {f"{f.get('kind')}|{f.get('component')}|{f.get('detail')}" for f in doc.get("failures") or []}
    keys |= {f"signature|{k}" for k, v in (doc.get("signatures") or {}).items() if v.get("count")}
    if doc.get("stopped_before"):
        keys.add(f"stopped_before|{doc['stopped_before']}")
    return keys


def _summarise(suite: str, doc: dict) -> dict:
    failures = sum(f.get("count", 1) for f in doc.get("failures") or [])
    stages = doc.get("stages") or []
    m: dict = {"failures": failures}
    if suite == "ci_attach":
        m |= {"stages_reached": sum(1 for s in stages if s.get("reached")), "stages_total": len(stages), "stopped_before": doc.get("stopped_before") or None}
        ok = bool(doc.get("complete"))
        text = "full attach" if ok else f"stopped before {doc.get('stopped_before') or 'unknown'}"
    elif suite == "soak":
        s = doc.get("soak") or {}
        m |= {"attach_success_rate": s.get("attach_success_rate"), "mbps_median": s.get("mbps_median"), "ues": s.get("ues"), "duration_s": s.get("duration_s")}
        ok = failures == 0 and (s.get("attach_success_rate") in (None, 1.0))
        rate = s.get("attach_success_rate")
        text = f"attach {round(rate * 100, 1)}%, {failures} failure(s)" if rate is not None else f"{failures} failure(s)"
    else:
        ok = failures == 0
        text = "no crashes" if ok else f"{failures} crash/hang finding(s)"
    return {"ok": ok, "text": text, "metrics": m}


def _regression(suite: str, prev: dict | None, cur: dict, prev_doc: dict | None, cur_doc: dict) -> list[str]:
    if prev is None:
        return []
    why = []
    pm, cm = prev["metrics"], cur["metrics"]
    if prev["ok"] and not cur["ok"]:
        why.append(f"passed before, now: {cur['text']}")
    if suite == "ci_attach" and cm["stages_reached"] < pm["stages_reached"]:
        why.append(f"reached {cm['stages_reached']} stages, was {pm['stages_reached']}")
    if suite == "soak":
        a, b = pm.get("attach_success_rate"), cm.get("attach_success_rate")
        if a is not None and b is not None and b < a - 0.05:
            why.append(f"attach success {round(a * 100, 1)}% to {round(b * 100, 1)}%")
        a, b = pm.get("mbps_median"), cm.get("mbps_median")
        if a and b is not None and b < 0.7 * a:
            why.append(f"median throughput {a} to {b} Mbit/s")
    new = sorted(_failure_keys(cur_doc) - _failure_keys(prev_doc or {}))
    if new and not cur["ok"]:
        why.append(f"{len(new)} new failure signature(s): " + "; ".join(k.split("|", 1)[1][:80] for k in new[:3]))
    return why


def suites(test_runs: list[tuple[dict, dict]]) -> list[dict]:
    """`test_runs` oldest first (failure-register kind). One entry per suite with pass/fail trend and regression flags."""
    by: dict[str, list[tuple[dict, dict]]] = {s: [] for s in SUITES}
    for run, doc in test_runs:
        by[suite_of(doc)].append((run, doc))
    out = []
    for sid, title in SUITES.items():
        items = by[sid]
        rows: list[dict] = []
        prev, prev_doc, last_ok_commit = None, None, None
        for run, doc in items:
            cur = _summarise(sid, doc)
            commit = doc.get("commit") if isinstance(doc.get("commit"), str) else None
            why = _regression(sid, prev, cur, prev_doc, doc)
            prev_commit = rows[-1]["commit"] if rows else None
            row = {"id": run["id"], "time": run["time"], "commit": commit, "ok": cur["ok"], "text": cur["text"], "metrics": cur["metrics"],
                   "regression": why, "commits": None, "flaky": False}
            if why:
                if commit and prev_commit and commit == prev_commit:
                    # Same commit, different outcome: not a code regression, the test is flaky or the environment changed.
                    row["flaky"] = True
                elif commit or prev_commit:
                    row["commits"] = {"from": last_ok_commit or prev_commit, "to": commit}
            if cur["ok"]:
                last_ok_commit = commit or last_ok_commit
            rows.append(row)
            prev, prev_doc = cur, doc
        recent = rows[-10:]
        out.append({"id": sid, "title": title, "runs": rows, "total": len(rows), "passed": sum(r["ok"] for r in rows),
                    "recent_pass_rate": round(100 * sum(r["ok"] for r in recent) / len(recent), 1) if recent else None,
                    "latest_regression": bool(rows and rows[-1]["regression"] and not rows[-1]["flaky"]),
                    "regressions": sum(1 for r in rows if r["regression"] and not r["flaky"])})
    return out


def bench(bench_runs: list[tuple[dict, dict]]) -> dict:
    """Manual bench tests, newest last. Per phone model: latest result and whether it got worse than the previous try."""
    entries = []
    for run, doc in bench_runs:
        entries.append({"id": run["id"], "time": run["time"], "phone_model": doc.get("phone_model", "?"), "result": doc.get("result"),
                        "notes": doc.get("notes", ""), "commit": doc.get("commit"), "band": doc.get("band"), "radio": doc.get("radio")})
    phones: dict[str, list[dict]] = {}
    for e in entries:
        phones.setdefault(e["phone_model"], []).append(e)
    summary = []
    for name, es in phones.items():
        last, prev = es[-1], es[-2] if len(es) > 1 else None
        worse = bool(prev and _RANK.get(last["result"], 0) < _RANK.get(prev["result"], 0))
        best = next((e for e in reversed(es) if e["result"] == "pass"), None)
        summary.append({"phone_model": name, "tries": len(es), "last_result": last["result"], "last_time": last["time"], "regression": worse,
                        "last_pass_commit": best["commit"] if best else None, "last_pass_time": best["time"] if best else None,
                        "regression_commits": {"from": prev["commit"], "to": last["commit"]} if prev and worse else None})
    summary.sort(key=lambda s: s["phone_model"].lower())
    return {"entries": list(reversed(entries)), "phones": summary}


class BenchError(ValueError):
    pass


def validate_bench(data) -> dict:
    """Clean user input for a manual bench record; raises BenchError with a message fit to show the user."""
    if not isinstance(data, dict):
        raise BenchError("expected a JSON object")
    phone = str(data.get("phone_model", "")).strip()
    result = str(data.get("result", "")).strip().lower()
    if not phone or len(phone) > 80:
        raise BenchError("phone_model is required (80 characters at most)")
    if result not in BENCH_RESULTS:
        raise BenchError("result must be one of: " + ", ".join(BENCH_RESULTS))
    notes = str(data.get("notes", "")).strip()
    if len(notes) > 4000:
        raise BenchError("notes are limited to 4000 characters")
    commit = str(data.get("commit", "") or "").strip()
    if commit and not re.fullmatch(r"[0-9a-fA-F]{7,40}", commit):
        raise BenchError("commit must be a git sha (7 to 40 hex characters) or empty")
    extra = {}
    for k in ("band", "radio"):
        v = str(data.get(k, "") or "").strip()
        if len(v) > 80:
            raise BenchError(f"{k} is limited to 80 characters")
        if v:
            extra[k] = v
    return {"kind": BENCH, "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "phone_model": phone, "result": result,
            "notes": notes, "commit": commit.lower() or None, **extra}


def record_bench(root: str, data) -> str:
    """Writes one bench record under <root>/bench/ (the only place the dashboard ever writes) and returns its id."""
    rec = validate_bench(data)
    folder = os.path.join(root, "bench")
    os.makedirs(folder, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", rec["phone_model"].lower()).strip("-")[:40] or "phone"
    stamp = rec["generated_at"].replace(":", "").replace("-", "")
    for n in range(100):
        name = f"bench-{stamp}-{slug}{'' if n == 0 else '-' + str(n)}.json"
        try:
            with open(os.path.join(folder, name), "x", encoding="utf-8") as f:
                json.dump(rec, f, indent=2)
            return f"bench/{name}"
        except FileExistsError:
            continue
    raise BenchError("could not pick a free file name")
