"""Test history panels: CI attach, soak and fuzz runs over time with regression flags, plus manual bench tests.

A regression is a run that is worse than the run before it. When both runs carry a `commit`, the flag says which commits it
happened between. A different outcome on the same commit is called flaky instead, because the code did not change.
Bench tests are recorded from the dashboard's Test history page or with `oran-homelab bench`.
"""

from oran_homelab import history
from oran_homelab.panels import FAIL, INFO, OK, UNKNOWN, WARN, Panel, Status


def _short(c):
    return c[:8] if c else "unknown"


class Suite(Panel):
    suite = ""
    area = "tests"
    stale_after_hours = 24 * 14
    fill = ""

    def accepts(self, doc):
        return (isinstance(doc, dict) and doc.get("kind") != "doctor" and doc.get("kind") != history.BENCH
                and (isinstance(doc.get("stages"), list) or isinstance(doc.get("signatures"), dict) or isinstance(doc.get("failures"), list))
                and history.suite_of(doc) == self.suite)

    def _suite(self, runs):
        s = history.suites([({"id": r.id, "time": r.time}, r.doc) for r in runs])
        return next(x for x in s if x["id"] == self.suite)

    def status(self, runs):
        if not runs:
            return Status(UNKNOWN, "No runs yet.", hint=self.fill)
        s = self._suite(runs)
        last = s["runs"][-1]
        metrics = [{"label": "Passed", "value": f"{s['passed']} of {s['total']}", "unit": ""}, {"label": "Recent pass rate", "value": s["recent_pass_rate"], "unit": "%"}]
        if s["latest_regression"]:
            where = f" between {_short(last['commits']['from'])} and {_short(last['commits']['to'])}" if last["commits"] else ""
            return Status(FAIL, f"Regression{where}: {last['regression'][0]}", metrics, "Compare this run with the previous one on the Runs page.")
        if not last["ok"]:
            return Status(FAIL, f"Latest run failed: {last['text']}", metrics, "Still failing, see the failure signatures on the Runs page.")
        if last["flaky"]:
            return Status(WARN, "Latest run passed, but the previous result changed on the same commit (flaky).", metrics, "Rerun to see whether it is the test or the environment.")
        return Status(OK, f"Latest run passed ({last['text']}).", metrics)

    def view(self, runs):
        if not runs:
            return [{"type": "text", "text": self.fill}]
        s = self._suite(runs)
        key = {"ci_attach": "stages_reached", "soak": "attach_success_rate", "fuzz": "failures"}[self.suite]
        pts = [{"t": r["time"], "v": r["metrics"][key]} for r in s["runs"] if isinstance(r["metrics"].get(key), (int, float))]
        rows = []
        for r in reversed(s["runs"][-20:]):
            flag = "flaky (same commit)" if r["flaky"] else "; ".join(r["regression"])
            rows.append([r["time"], _short(r["commit"]), {"text": "pass" if r["ok"] else "fail", "level": "ok" if r["ok"] else "fail"}, r["text"],
                         {"text": flag, "level": "warn" if r["flaky"] else "fail"} if flag else ""])
        out = [{"type": "series", "title": {"ci_attach": "Attach stages reached", "soak": "Attach success rate", "fuzz": "Findings per run"}[self.suite], "points": pts},
               {"type": "table", "title": "Latest 20 runs", "columns": ["Time", "Commit", "Result", "Outcome", "Regression flag"], "rows": rows}]
        return out


class CiAttach(Suite):
    id, title, suite, order = "tests-ci-attach", "CI attach (simulated phone)", "ci_attach", 10
    description = "The Attach workflow: gNB + srsUE over ZMQ against Open5GS, traced stage by stage."
    fill = "Save the Attach workflow's trace.json (or `oran-homelab trace --json`) in the runs folder."


class Soak(Suite):
    id, title, suite, order = "tests-soak", "Soak runs", "soak", 20
    description = "Multi-UE attach/detach churn with traffic."
    fill = "Run `oran-soak --json runs/soak-1.json`."


class Fuzz(Suite):
    id, title, suite, order = "tests-fuzz", "Fuzz results", "fuzz", 30
    description = "Sanitizer crashes and hangs imported from libFuzzer logs."
    fill = "Run `python -m oran_soak.fuzz logs/*.log --into runs/fuzz-1.json`."


class Bench(Panel):
    id, title, area, order = "tests-bench", "Manual bench tests (phones)", "tests", 40
    description = "Phones you tried by hand. Record one on the Test history page or with `oran-homelab bench`."

    def accepts(self, doc):
        return isinstance(doc, dict) and doc.get("kind") == history.BENCH

    def _b(self, runs):
        return history.bench([({"id": r.id, "time": r.time}, r.doc) for r in runs])

    def status(self, runs):
        if not runs:
            return Status(UNKNOWN, "No bench tests recorded.", hint="Record one: oran-homelab bench --phone \"Pixel 8\" --result pass --notes \"...\"")
        b = self._b(runs)
        worse = [p for p in b["phones"] if p["regression"]]
        metrics = [{"label": "Phones tried", "value": len(b["phones"]), "unit": ""}, {"label": "Passing now", "value": sum(p["last_result"] == "pass" for p in b["phones"]), "unit": ""}]
        if worse:
            return Status(WARN, "Worse than last time: " + ", ".join(p["phone_model"] for p in worse), metrics, "Compare the gNB commits of the passing and failing tries.")
        if all(p["last_result"] == "fail" for p in b["phones"]):
            return Status(FAIL, "Every phone's latest try failed.", metrics, "")
        return Status(OK, f"{metrics[1]['value']} of {len(b['phones'])} phone model(s) pass on the latest try.", metrics)

    def view(self, runs):
        if not runs:
            return [{"type": "text", "text": "No bench tests recorded yet."}]
        b = self._b(runs)
        lv = {"pass": "ok", "partial": "warn", "fail": "fail"}
        return [{"type": "table", "title": "By phone model", "columns": ["Phone", "Latest", "Tries", "Last passing commit", "Flag"],
                 "rows": [[p["phone_model"], {"text": p["last_result"], "level": lv.get(p["last_result"], "info")}, p["tries"], _short(p["last_pass_commit"]),
                           {"text": "worse than previous try", "level": "fail"} if p["regression"] else ""] for p in b["phones"]]},
                {"type": "table", "title": "Log", "columns": ["Time", "Phone", "Result", "Commit", "Notes"],
                 "rows": [[e["time"], e["phone_model"], {"text": e["result"], "level": lv.get(e["result"], "info")}, _short(e["commit"]), e["notes"]] for e in b["entries"][:30]]}]


PANELS = [CiAttach(), Soak(), Fuzz(), Bench()]
