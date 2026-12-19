"""`oran-homelab report`: one redacted support archive plus a standalone HTML report.

Bundles the doctor result, the attach trace, the latest soak register, the spec-coverage scan and the log tails.
Everything is passed through the redactor before it is written, so the archive is safe to attach to a support ticket.
"""

import html
import io
import json
import os
import zipfile
from datetime import datetime, timezone

from . import __version__
from .panels import FAIL, INFO, OK, UNKNOWN, WARN, rollup
from .redact import Redactor
from .schemas import SCHEMA_VERSION, validate

LOG_TAIL_LINES = 2000
SECTIONS = ("doctor", "trace", "soak", "spec_coverage")
FILE_NAMES = {"doctor": "doctor.json", "trace": "trace.json", "soak": "soak.json", "spec_coverage": "spec-coverage.json"}


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def config_secrets(cfg) -> list[str]:
    """Values from homelab.toml that must never appear in the archive."""
    out: list[str] = []
    for s in getattr(cfg, "sims", None) or []:
        out += [s.imsi, s.key, s.opc]
    return out


def tail(text: str, n: int = LOG_TAIL_LINES) -> str:
    lines = text.splitlines()
    return "\n".join(lines[-n:]) + "\n"


def build(sections: dict, logs: dict, cfg=None, redact: bool = True) -> dict:
    """sections: kind -> parsed JSON or None. logs: archive name -> text. Returns {files, manifest, html}."""
    rd = Redactor(config_secrets(cfg)) if redact else None
    clean = (lambda x: rd.data(x)) if rd else (lambda x: x)
    clean_text = rd.text if rd else (lambda x: x)
    files: dict[str, str] = {}
    meta: dict[str, dict] = {}
    docs: dict[str, dict] = {}
    for kind in SECTIONS:
        doc = sections.get(kind)
        if doc is None:
            meta[kind] = {"status": "missing", "note": "no input found"}
            continue
        problems = validate(doc)
        if problems:
            meta[kind] = {"status": "skipped", "note": "does not match the schema: " + "; ".join(problems[:3])}
            continue
        docs[kind] = clean(doc)
        files[FILE_NAMES[kind]] = json.dumps(docs[kind], indent=2) + "\n"
        meta[kind] = {"status": "included", "file": FILE_NAMES[kind]}
    log_files = {}
    for name, text in logs.items():
        log_files[f"logs/{name}"] = clean_text(tail(text))
    files.update(log_files)
    page = render_html(docs, log_files, meta, redact)
    files["report.html"] = page
    files["README.txt"] = README
    manifest = {
        "kind": "report", "schema_version": SCHEMA_VERSION, "generated_at": now_iso(), "tool_version": __version__,
        "sections": meta,
        "files": [],
        "redaction": {"applied": redact, "counts": dict(rd.counts) if rd else {}},
    }
    manifest["files"] = [{"name": n, "bytes": len(t.encode())} for n, t in sorted(files.items())]
    files["manifest.json"] = json.dumps(manifest, indent=2) + "\n"
    return {"files": files, "manifest": manifest, "html": page}


README = """ORAN homelab support archive
============================
report.html     standalone report, open it in any browser (print to PDF if you need a PDF)
manifest.json   index of this archive and how many values were redacted
doctor.json, trace.json, soak.json, spec-coverage.json   machine-readable outputs (schemas: `oran-homelab schema`)
logs/           the last 2000 lines of each log

IMSI/IMEI numbers, keys and secrets, IP and MAC addresses were replaced before writing. The same original value always
gets the same placeholder (IMSI-1, IP-2, ...), so one subscriber or peer can be followed through the logs.
Redaction is pattern based: read the files before sending them outside your organisation.
"""


def write_zip(path: str, files: dict[str, str]) -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in sorted(files.items()):
            zi = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))  # fixed time: identical input gives an identical archive
            zi.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(zi, text)
    with open(path, "wb") as f:
        f.write(buf.getvalue())


# ---------------------------------------------------------------- HTML

CSS = """
body{font:15px/1.5 system-ui,sans-serif;margin:0;background:#f6f7f9;color:#1b1f24}
main{max-width:980px;margin:0 auto;padding:24px}
h1{margin:0 0 4px}h2{margin:32px 0 8px;border-bottom:1px solid #d0d5db;padding-bottom:4px}
.sub{color:#59636e}table{border-collapse:collapse;width:100%;background:#fff}
th,td{border:1px solid #d9dde2;padding:5px 9px;text-align:left;vertical-align:top}th{background:#eef0f3}
.pill{display:inline-block;border-radius:10px;padding:0 9px;font-weight:600;font-size:13px}
.ok{background:#d6f2dc;color:#14612a}.warn{background:#fdf0c4;color:#7a5600}.fail{background:#fbd5d5;color:#8a1212}
.info,.unknown{background:#e4e7eb;color:#4a525a}
.bar{background:#e4e7eb;height:10px;border-radius:5px;min-width:120px}.bar>i{display:block;height:10px;border-radius:5px;background:#2c7be5}
pre{background:#14181d;color:#d8dee4;padding:12px;overflow:auto;max-height:420px;font-size:12px}
details{margin:8px 0}summary{cursor:pointer;font-weight:600}code{background:#e9ecef;padding:0 4px;border-radius:3px}
@media print{body{background:#fff}pre{max-height:none;white-space:pre-wrap}details>*{display:block}}
"""


def e(x) -> str:
    return html.escape(str(x), quote=True)


def pill(cls: str, text: str) -> str:
    return f'<span class="pill {e(cls)}">{e(text)}</span>'


DOCTOR_LEVEL = {"PASS": OK, "WARN": WARN, "FAIL": FAIL}


def _doctor(doc) -> str:
    n = {s: sum(r["status"] == s for r in doc["results"]) for s in ("PASS", "WARN", "FAIL")}
    rows = "".join(f"<tr><td>{pill(DOCTOR_LEVEL[r['status']], r['status'])}</td><td>{e(r['name'])}</td><td>{e(r['msg'])}"
                   + (f"<br><b>Fix:</b> {e(r['fix'])}" if r.get("fix") else "") + "</td></tr>"
                   for r in sorted(doc["results"], key=lambda r: ("FAIL", "WARN", "PASS").index(r["status"])))
    return f"<p>{n['PASS']} passed, {n['WARN']} warnings, {n['FAIL']} failed.</p><table><tr><th>Status</th><th>Check</th><th>Result</th></tr>{rows}</table>"


def _register(doc) -> str:
    out = ["<table><tr><th></th><th>Attach stage</th></tr>"]
    out += [f"<tr><td>{pill(OK, 'reached') if s['reached'] else pill(FAIL, 'not seen')}</td><td>{e(s['title'])}</td></tr>" for s in doc["stages"]]
    out.append("</table>")
    if doc.get("complete"):
        out.append("<p>A full attach with a PDU session was seen.</p>")
    elif doc.get("stopped_before"):
        title = next((s["title"] for s in doc["stages"] if s["id"] == doc["stopped_before"]), doc["stopped_before"])
        out.append(f"<p><b>Stopped before:</b> {e(title)}<br><b>Likely cause:</b> {e(doc.get('hint', ''))}</p>")
    if doc["signatures"]:
        rows = "".join(f"<tr><td>{e(k)}</td><td>{e(v['count'])}</td><td>{e(v['hint'])}<br><code>{e(v['example'])}</code></td></tr>"
                       for k, v in doc["signatures"].items())
        out.append(f"<h3>Known problems seen</h3><table><tr><th>Signature</th><th>Count</th><th>What it means</th></tr>{rows}</table>")
    if doc["possible_spec_gaps"]:
        out.append(f"<h3>Possible unsupported spec features ({len(doc['possible_spec_gaps'])})</h3><ul>"
                   + "".join(f"<li><code>{e(g)}</code></li>" for g in doc["possible_spec_gaps"][:25]) + "</ul>")
    return "".join(out)


def _soak(doc) -> str:
    s = doc["soak"]
    rate = s.get("attach_success_rate")
    out = [f"<p>{e(s['duration_s'])} s with {e(s['ues'])} UEs. Attach {e(s['attach_ok'])}/{e(s['attach_attempts'])}"
           + (f" ({rate * 100:.1f}%)" if rate is not None else "")
           + f", detach {e(s['detach_ok'])}/{e(s['detach_attempts'])}. Mbit/s min/median/max: "
           f"{e(s.get('mbps_min'))}/{e(s.get('mbps_median'))}/{e(s.get('mbps_max'))}.</p>"]
    if doc["failures"]:
        rows = "".join(f"<tr><td>{e(f['t_s'])}</td><td>{e(f['kind'])}</td><td>{e(f['component'])}</td><td>{e(f['count'])}</td><td>{e(f['detail'])}</td></tr>"
                       for f in sorted(doc["failures"], key=lambda f: f["t_s"])[:100])
        out.append(f"<table><tr><th>t (s)</th><th>Kind</th><th>Where</th><th>Count</th><th>Detail</th></tr>{rows}</table>")
    else:
        out.append(f"<p>{pill(OK, 'No failures recorded')}</p>")
    return "".join(out)


def _spec(doc) -> str:
    src = doc.get("source", {})
    rows = []
    for key, r in doc["summary"].items():
        scoped = r["total"] - r.get("out_of_scope", 0)
        pct = 100 * r.get("implemented", 0) / scoped if scoped else 0
        rows.append(f"<tr><td>{e(key)}</td><td>{e(r['total'])}</td><td>{e(r.get('implemented', 0))}</td><td>{scoped - r.get('implemented', 0)}</td>"
                    f"<td><div class=bar><i style='width:{pct:.0f}%'></i></div></td><td>{pct:.0f}%</td></tr>")
    missing = [i for i in doc["items"] if i.get("status") == "missing" and i.get("kind") == "message"][:30]
    out = [f"<p>Scanned <code>{e(src.get('branch', '?'))}</code> @ <code>{e(str(src.get('commit', ''))[:10])}</code>.</p>",
           "<table><tr><th>Area</th><th>Total</th><th>Implemented</th><th>Not implemented</th><th colspan=2>Implemented share</th></tr>" + "".join(rows) + "</table>"]
    if missing:
        out.append("<h3>Missing messages (first 30)</h3><ul>" + "".join(f"<li>{e(i['id'])}</li>" for i in missing) + "</ul>")
    return "".join(out)


def levels(docs) -> dict[str, str]:
    """Health level per section, using the same levels as the dashboard panels."""
    out = {}
    if "doctor" in docs:
        out["doctor"] = rollup(DOCTOR_LEVEL[r["status"]] for r in docs["doctor"]["results"])
    if "trace" in docs:
        out["trace"] = OK if docs["trace"]["complete"] else WARN
    if "soak" in docs:
        d = docs["soak"]
        out["soak"] = FAIL if any(f["kind"] in ("crash", "assert") for f in d["failures"]) else WARN if d["failures"] else OK
    if "spec_coverage" in docs:
        out["spec_coverage"] = INFO
    return out


OVERALL = {OK: "No blocking problems found", WARN: "Needs a look", FAIL: "Setup has failures", UNKNOWN: "No data"}


def _status_pill(docs) -> str:
    level = rollup(levels(docs).values())
    return pill(level, OVERALL[level])


def render_html(docs: dict, logs: dict, meta: dict, redacted: bool) -> str:
    titles = {"doctor": ("Setup doctor", _doctor), "trace": ("Phone attach trace", _register),
              "soak": ("Soak test", _soak), "spec_coverage": ("5G spec coverage", _spec)}
    body = []
    for kind, (title, fn) in titles.items():
        body.append(f"<h2>{e(title)}</h2>")
        if kind in docs:
            body.append(fn(docs[kind]))
        else:
            m = meta.get(kind, {})
            body.append(f"<p>{pill(UNKNOWN, m.get('status', 'missing'))} {e(m.get('note', ''))}</p>")
    if logs:
        body.append("<h2>Logs (last lines)</h2>")
        body += [f"<details><summary>{e(n)}</summary><pre>{e(t)}</pre></details>" for n, t in logs.items()]
    note = ("Subscriber identities, keys, secrets, IP and MAC addresses were replaced with placeholders."
            if redacted else "<b>Not redacted.</b> This report may contain subscriber identities, keys and addresses.")
    return (f"<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<title>ORAN homelab report</title><style>{CSS}</style></head><body><main>"
            f"<h1>ORAN homelab report</h1><div class=sub>Generated {now_iso()} by oran-homelab {e(__version__)}. {note}</div>"
            f"<p>{_status_pill(docs)}</p>{''.join(body)}</main></body></html>\n")


# ---------------------------------------------------------------- collection

def load_json(path: str):
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def newest_of_kind(folder: str, kind: str):
    """Most recently written JSON in `folder` whose own `kind` is `kind` (files without a kind are ignored)."""
    best = None
    folder = os.path.expanduser(folder)
    for dirpath, _, names in os.walk(folder):
        for n in names:
            if not n.endswith(".json"):
                continue
            p = os.path.join(dirpath, n)
            doc = load_json(p)
            if isinstance(doc, dict) and doc.get("kind") == kind:
                m = os.path.getmtime(p)
                if best is None or m > best[0]:
                    best = (m, doc)
    return best[1] if best else None
