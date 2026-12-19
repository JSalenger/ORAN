import json
import os
import sys
import tempfile
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from oran_homelab import dashboard as db
from oran_homelab import panels as pn

HERE = os.path.dirname(os.path.abspath(__file__))
EXAMPLE = os.path.join(os.path.dirname(HERE), "examples", "panels", "gpsdo-lock.panel.json")
DOCTOR = {"kind": "doctor", "generated_at": "2026-12-19T10:00:00Z", "results": [
    {"name": "UHD", "status": "PASS", "msg": "ok"}, {"name": "Clock sync", "status": "WARN", "msg": "unsynced", "fix": "enable chrony"},
    {"name": "homelab.toml", "status": "PASS", "msg": "ok"}]}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.addCleanup(self.tmp.cleanup)

    def put(self, rel, doc):
        path = os.path.join(self.dir, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(doc if isinstance(doc, str) else json.dumps(doc))
        return path

    def overview(self, plugins=None):
        reg = pn.build_registry(self.dir, plugins)
        return reg.overview(db.Store(self.dir).context()), reg


class Rollup(unittest.TestCase):
    def test_rollup(self):
        self.assertEqual(pn.rollup(["ok", "warn"]), "warn")
        self.assertEqual(pn.rollup(["ok", "fail", "warn"]), "fail")
        self.assertEqual(pn.rollup(["info", "unknown"]), "unknown")
        self.assertEqual(pn.rollup(["ok", "info", "unknown"]), "ok")

    def test_paths(self):
        d = {"a": {"b": [{"c": 1}, {"c": 2}]}, "m": {"x": 3}}
        self.assertEqual(pn.get_path(d, "a.b.*.c"), [1, 2])
        self.assertEqual(pn.get_path(d, "a.b.1.c"), [2])
        self.assertEqual(pn.get_path(d, "m.*"), [3])
        self.assertEqual(pn.get_path(d, "nope.x"), [])
        self.assertEqual(pn.fill("{a.b.0.c} and {zzz}", d), "1 and ?")


class Schema(unittest.TestCase):
    def test_example_valid_and_bad_rejected(self):
        schema = pn.load_schema()
        with open(EXAMPLE) as f:
            spec = json.load(f)
        self.assertEqual(pn.validate(spec, schema), [])
        self.assertTrue(pn.validate({**spec, "area": "moon"}, schema))
        self.assertTrue(pn.validate({**spec, "colour": "red"}, schema))
        bad = dict(spec)
        del bad["match"]
        self.assertTrue(pn.validate(bad, schema))
        self.assertTrue(pn.validate({**spec, "id": "Bad Id"}, schema))


class Overview(Base):
    def test_empty_folder_is_all_unknown_with_instructions(self):
        o, _ = self.overview()
        self.assertEqual(o["overall"], "unknown")
        self.assertEqual({a["level"] for a in o["areas"]}, {"unknown"})
        self.assertEqual(len(o["missing"]), 8)

    def test_doctor_feeds_radio_clock_host(self):
        self.put("doctor.json", DOCTOR)
        o, _ = self.overview()
        lv = {a["id"]: a["level"] for a in o["areas"]}
        self.assertEqual((lv["radio"], lv["clock"], lv["host"]), ("ok", "unknown", "warn"))   # host sync is a "host" check in hardware.py
        self.assertEqual(o["overall"], "warn")
        self.assertIn("chrony", o["attention"][0]["hint"])

    def test_failed_attach_is_fail_and_core_link_separate(self):
        self.put("t.json", {"complete": False, "stopped_before": "ul_nas", "hint": "check Ki", "stages": [
            {"id": "ng_setup", "title": "NG", "reached": True}, {"id": "dl_nas", "title": "DL", "reached": True},
            {"id": "ul_nas", "title": "UL", "reached": False}, {"id": "ics_request", "title": "ICS", "reached": False}], "signatures": {}, "recent_errors": []})
        o, _ = self.overview()
        lv = {a["id"]: a["level"] for a in o["areas"]}
        self.assertEqual(lv["ues"], "fail")
        self.assertEqual(lv["core"], "warn")   # ng_setup ok, ics_request never reached
        self.assertEqual(o["overall"], "fail")

    def test_spec_coverage_panel_is_info_only(self):
        self.put("s.json", {"source": {"commit": "a", "branch": "b", "date": "2026-12-01T00:00:00Z"},
                            "items": [{"id": "1", "protocol": "rrc", "kind": "message", "name": "x", "status": "missing"}]})
        o, _ = self.overview()
        cov = next(p for p in o["panels"] if p["id"] == "spec-coverage")
        self.assertEqual(cov["status"]["level"], "info")   # a number to read; does not colour the overall status

    def test_spec_regression_warns(self):
        def s(date, st):
            return {"source": {"date": date}, "items": [{"id": "1", "protocol": "rrc", "kind": "message", "name": "x", "status": st}]}
        self.put("a.json", s("2026-12-01T00:00:00Z", "implemented"))
        self.put("b.json", s("2026-12-02T00:00:00Z", "missing"))
        o, _ = self.overview()
        cov = next(p for p in o["panels"] if p["id"] == "spec-coverage")
        self.assertEqual(cov["status"]["level"], "warn")


class JsonPanels(Base):
    def setUp(self):
        super().setUp()
        with open(EXAMPLE) as f:
            self.put("panels/gps.panel.json", f.read())

    def test_json_panel_ok_fail_and_series(self):
        self.put("clock1.json", {"kind": "clock_status", "generated_at": "2026-12-19T09:00:00Z", "state": "locked", "satellites": 7})
        self.put("clock2.json", {"kind": "clock_status", "generated_at": "2026-12-19T10:00:00Z", "state": "unlocked", "satellites": 2})
        o, reg = self.overview()
        p = next(p for p in o["panels"] if p["id"] == "gpsdo-lock")
        self.assertEqual(p["status"]["level"], "fail")
        self.assertEqual(p["status"]["summary"], "unlocked, 2 satellites")
        self.assertIn("antenna", p["status"]["hint"])
        full = reg.evaluate(db.Store(self.dir).context(), with_view="gpsdo-lock")
        w = next(x for x in full if x["id"] == "gpsdo-lock")["widgets"]
        self.assertEqual([pt["v"] for pt in next(x for x in w if x["type"] == "series")["points"]], [7, 2])

    def test_unlisted_value_warns_and_missing_data_is_unknown(self):
        o, _ = self.overview()
        self.assertEqual(next(p for p in o["panels"] if p["id"] == "gpsdo-lock")["status"]["level"], "unknown")
        self.put("c.json", {"kind": "clock_status", "state": "weird", "satellites": 1})
        o, _ = self.overview()
        self.assertEqual(next(p for p in o["panels"] if p["id"] == "gpsdo-lock")["status"]["level"], "warn")

    def test_stale_ok_turns_warn(self):
        self.put("c.json", {"kind": "clock_status", "generated_at": "2020-01-01T00:00:00Z", "state": "locked", "satellites": 9})
        o, _ = self.overview()
        p = next(p for p in o["panels"] if p["id"] == "gpsdo-lock")
        self.assertEqual(p["status"]["level"], "warn")
        self.assertIn("stale", p["status"]["summary"])

    def test_bad_panel_file_is_reported_not_fatal(self):
        self.put("panels/bad.panel.json", {"schema": "oran-panel/1", "id": "x", "title": "t", "area": "nowhere", "match": {}})
        self.put("panels/broken.panel.json", "{nope")
        o, _ = self.overview()
        self.assertEqual(len(o["plugin_errors"]), 2)
        self.assertTrue(any(p["id"] == "gpsdo-lock" for p in o["panels"]))


class PythonPlugins(Base):
    def plugin(self, body):
        d = os.path.join(self.dir, "plug")
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "mine.py"), "w") as f:
            f.write(body)
        return [d]

    def test_python_plugin_and_crash_isolation(self):
        dirs = self.plugin('''
from oran_homelab.panels import Panel, Status, OK
class Good(Panel):
    id, title, area = "good", "Good", "tests"
    def accepts(self, doc): return isinstance(doc, dict) and doc.get("kind") == "mine"
    def status(self, runs): return Status(OK, f"{len(runs)} runs")
    def view(self, runs): return [{"type": "stat", "label": "n", "value": len(runs)}, {"type": "bogus"}]
class Boom(Panel):
    id, title, area = "boom", "Boom", "tests"
    def status(self, runs): raise RuntimeError("kaput")
def register(reg):
    reg.add(Good()); reg.add(Boom())
''')
        self.put("m.json", {"kind": "mine"})
        o, reg = self.overview(dirs)
        by = {p["id"]: p for p in o["panels"]}
        self.assertEqual(by["good"]["status"]["level"], "ok")
        self.assertEqual(by["boom"]["status"]["level"], "warn")
        self.assertIn("kaput", by["boom"]["status"]["summary"])
        w = next(p for p in reg.evaluate(db.Store(self.dir).context(), with_view="good") if p["id"] == "good")["widgets"]
        self.assertEqual(w[1]["type"], "text")   # unknown widget replaced, not fatal

    def test_python_in_data_folder_is_never_run(self):
        self.put("panels/evil.py", "raise SystemExit('should not run')")
        o, _ = self.overview()
        self.assertEqual(o["plugin_errors"], [])

    def test_duplicate_id_and_bad_area_reported(self):
        dirs = self.plugin('''
from oran_homelab.panels import Panel, Status
class A(Panel):
    id, title, area = "attach", "dup", "tests"
    def status(self, runs): return Status()
def register(reg): reg.add(A())
''')
        o, _ = self.overview(dirs)
        self.assertEqual(len(o["plugin_errors"]), 1)


class Http(Base):
    def setUp(self):
        super().setUp()
        self.put("doctor.json", DOCTOR)
        self.srv, _ = db.serve_in_thread(self.dir)
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def get(self, path):
        try:
            with urllib.request.urlopen(self.base + path) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_api(self):
        code, body = self.get("/api/overview")
        self.assertEqual(code, 200)
        self.assertEqual(json.loads(body)["overall"], "warn")
        code, body = self.get("/api/panel?id=hw-host")
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(body)["widgets"])
        self.assertEqual(self.get("/api/panel?id=nope")[0], 404)
        self.assertEqual(self.get("/api/panel-schema")[0], 200)

    def test_static_whitelist(self):
        for name in ("app.js", "common.js", "runs.js", "history.js", "style.css"):
            self.assertEqual(self.get("/static/" + name)[0], 200, name)
        self.assertEqual(self.get("/static/..%2Fdashboard.py")[0], 404)
        self.assertEqual(self.get("/static/index.html")[0], 404)
        self.assertEqual(self.get("/static/nothing.js")[0], 404)


if __name__ == "__main__":
    unittest.main()
