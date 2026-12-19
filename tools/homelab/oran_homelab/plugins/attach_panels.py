"""Built-in panels fed by `oran-homelab trace --json` and `oran-soak --json` (the failure register)."""

from oran_homelab.panels import FAIL, OK, UNKNOWN, WARN, Panel, Status

CORE_STAGES = ("ng_setup", "dl_nas", "ics_request")   # steps that need the AMF to answer


def is_register(doc):
    return isinstance(doc, dict) and (isinstance(doc.get("stages"), list) or isinstance(doc.get("signatures"), dict)
                                      or isinstance(doc.get("failures"), list))


class _Register(Panel):
    fill_hint = "Run `oran-homelab trace --json` on gNB and Open5GS logs, saving the output in the runs folder."
    stale_after_hours = 24 * 14

    def accepts(self, doc):
        return is_register(doc)

    def _latest(self, runs):
        return runs[-1].doc if runs else None


class Attach(_Register):
    id, title, area, order = "attach", "Phone attach", "ues", 10
    description = "How far the newest attach got, from the gNB log."

    def accepts(self, doc):
        return is_register(doc) and bool(doc.get("stages"))

    def status(self, runs):
        d = self._latest(runs)
        if not d:
            return Status(UNKNOWN, "No attach trace yet.", hint=self.fill_hint)
        stages = d["stages"]
        done = sum(1 for s in stages if s.get("reached"))
        if d.get("complete"):
            return Status(OK, "Full attach with a PDU session.", [{"label": "Stages reached", "value": f"{done}/{len(stages)}"}])
        stop = next((s.get("title") for s in stages if s.get("id") == d.get("stopped_before")), d.get("stopped_before") or "unknown")
        return Status(FAIL, f"Attach stopped before: {stop}.", [{"label": "Stages reached", "value": f"{done}/{len(stages)}"}], d.get("hint") or "")

    def view(self, runs):
        d = self._latest(runs)
        if not d:
            return [{"type": "text", "text": self.fill_hint}]
        rows = [[s.get("title", s.get("id")), {"text": "reached" if s.get("reached") else "not reached", "level": "ok" if s.get("reached") else "fail"}]
                for s in d["stages"]]
        out = [{"type": "table", "title": "Attach stages", "columns": ["Stage", "Result"], "rows": rows}]
        if d.get("hint") and not d.get("complete"):
            out.append({"type": "text", "text": d["hint"]})
        pts = [{"t": r.time, "v": sum(1 for s in r.doc["stages"] if s.get("reached"))} for r in runs]
        out.append({"type": "series", "title": "Attach stages reached per run", "points": pts})
        return out


class CoreLink(_Register):
    id, title, area, order = "core-link", "gNB to core link", "core", 10
    description = "Whether the gNB reached the AMF and got answers (NG Setup, NAS, context setup)."

    def accepts(self, doc):
        return is_register(doc) and any(s.get("id") in CORE_STAGES for s in doc.get("stages") or [])

    def status(self, runs):
        d = self._latest(runs)
        if not d:
            return Status(UNKNOWN, "No trace yet.", hint=self.fill_hint)
        st = {s["id"]: s.get("reached") for s in d["stages"] if s.get("id") in CORE_STAGES}
        if not st.get("ng_setup"):
            return Status(FAIL, "NG Setup with the AMF did not complete.", hint="Check the AMF address and port, PLMN and TAC, and that Open5GS is running.")
        if all(st.values()):
            return Status(OK, "AMF answered NG Setup, NAS and context setup.")
        later = [i for i, v in st.items() if not v]
        return Status(WARN, f"NG Setup worked. Not reached: {', '.join(later)}.", hint="The core answered the gNB but a later step did not. See the attach panel.")


class GnbErrors(_Register):
    id, title, area, order = "gnb-errors", "gNB log problems", "gnb", 10
    description = "Known failure signatures and recent error lines from the gNB log."

    def status(self, runs):
        d = self._latest(runs)
        if not d:
            return Status(UNKNOWN, "No gNB log analysed yet.", hint=self.fill_hint)
        sigs = d.get("signatures") or {}
        hits = sum(e.get("count", 0) for e in sigs.values())
        errs = len(d.get("recent_errors") or [])
        m = [{"label": "Signature hits", "value": hits}, {"label": "Error lines", "value": errs}]
        if hits:
            top = max(sigs.items(), key=lambda kv: kv[1].get("count", 0))
            return Status(WARN, f"{hits} known problem line(s). Most common: {top[0]}.", m, top[1].get("hint", ""))
        return Status(WARN if errs else OK, f"{errs} error line(s), no known signatures." if errs else "No known problems in the log.", m)

    def view(self, runs):
        d = self._latest(runs)
        if not d:
            return [{"type": "text", "text": self.fill_hint}]
        sigs = sorted((d.get("signatures") or {}).items(), key=lambda kv: -kv[1].get("count", 0))
        out = [{"type": "table", "title": "Failure signatures", "columns": ["Signature", "Count", "Example", "Hint"],
                "rows": [[k, v.get("count", 0), v.get("example", ""), v.get("hint", "")] for k, v in sigs]}]
        if d.get("recent_errors"):
            out.append({"type": "list", "title": "Recent error lines", "items": [str(e) for e in d["recent_errors"][:30]]})
        return out


class Soak(_Register):
    id, title, area, order = "soak", "Soak test", "tests", 10
    description = "Long-run attach/detach soak results."

    def accepts(self, doc):
        return is_register(doc) and isinstance(doc.get("soak"), dict)

    def status(self, runs):
        d = self._latest(runs)
        if not d:
            return Status(UNKNOWN, "No soak run yet.", hint="Write `oran-soak --json` output into the runs folder.")
        n = sum(f.get("count", 1) for f in d.get("failures") or [])
        m = [{"label": k, "value": v} for k, v in list(d["soak"].items())[:4]]
        return Status(FAIL if n else OK, f"{n} failure(s) recorded." if n else "No failures recorded.", m,
                      "See the failure list for the first failing component." if n else "")

    def view(self, runs):
        d = self._latest(runs)
        if not d:
            return []
        return [{"type": "kv", "title": "Soak summary", "items": [[k, "-" if v is None else v] for k, v in d["soak"].items()]},
                {"type": "table", "title": "Failures", "columns": ["Kind", "Component", "Count", "Detail"],
                 "rows": [[f.get("kind"), f.get("component"), f.get("count", 1), f.get("detail")] for f in d.get("failures") or []]}]


PANELS = [Attach(), CoreLink(), GnbErrors(), Soak()]
