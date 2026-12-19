"""Built-in panel fed by `python -m spec_coverage scan --json`: what the stack is missing."""

from oran_homelab.panels import INFO, UNKNOWN, WARN, Panel, Status

HAVE = "implemented"


def _rows(doc):
    summ = doc.get("summary")
    if not isinstance(summ, dict):
        summ = {}
        for i in doc["items"]:
            r = summ.setdefault(f"{i.get('protocol')}/{i.get('kind')}", {"total": 0})
            r["total"] += 1
            r[i.get("status")] = r.get(i.get("status"), 0) + 1
    out = []
    for key, r in summ.items():
        proto, _, kind = key.partition("/")
        scoped = r.get("total", 0) - r.get("out_of_scope", 0)
        out.append((proto, kind, scoped, r.get(HAVE, 0), r.get("packed_unused", 0), r.get("missing", 0)))
    return out


def message_pct(doc):
    rows = [r for r in _rows(doc) if r[1] == "message"]
    scoped = sum(r[2] for r in rows)
    return round(100 * sum(r[3] for r in rows) / scoped, 1) if scoped else None


class SpecGaps(Panel):
    id, title, area, order = "spec-coverage", "Spec coverage", "spec", 20
    description = "Which 3GPP messages and information elements the stack handles. Name-based scan: bench testing is the proof."

    def accepts(self, doc):
        return isinstance(doc, dict) and isinstance(doc.get("items"), list) and isinstance(doc.get("source"), dict)

    def status(self, runs):
        if not runs:
            return Status(UNKNOWN, "No spec scan yet.", hint="Run `python -m spec_coverage scan --json` and save it in the runs folder.")
        d = runs[-1].doc
        pct = message_pct(d)
        gaps = sum(1 for i in d["items"] if i.get("status") not in (HAVE, "out_of_scope"))
        m = [{"label": "Messages implemented", "value": pct, "unit": "%"}, {"label": "Features to add", "value": gaps}]
        if len(runs) > 1:
            prev = message_pct(runs[-2].doc)
            if pct is not None and prev is not None and pct < prev:
                return Status(WARN, f"Message coverage dropped from {prev}% to {pct}%.", m, "Compare the two scans on the Runs page to see what regressed.")
        return Status(INFO, f"{pct}% of messages implemented, {gaps} features still to add.", m)

    def view(self, runs):
        if not runs:
            return [{"type": "text", "text": "Run `python -m spec_coverage scan --json` and save it in the runs folder."}]
        d = runs[-1].doc
        rows = [[p, k, tot, h, {"text": str(u), "level": "warn" if u else "ok"}, {"text": str(m), "level": "fail" if m else "ok"}]
                for p, k, tot, h, u, m in _rows(d)]
        gaps = [f"{i.get('protocol')} {i.get('name')} ({i.get('status')})" for i in d["items"] if i.get("status") not in (HAVE, "out_of_scope")]
        pts = [{"t": r.time, "v": message_pct(r.doc)} for r in runs if message_pct(r.doc) is not None]
        return [{"type": "series", "title": "Messages implemented over time", "unit": "%", "points": pts},
                {"type": "table", "title": "Coverage by protocol", "columns": ["Protocol", "Kind", "In scope", "Implemented", "Packed, unused", "Missing"], "rows": rows},
                {"type": "list", "title": f"Features to add ({len(gaps)}, first 200)", "items": gaps[:200]}]


PANELS = [SpecGaps()]
