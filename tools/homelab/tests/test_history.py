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
from oran_homelab import history
from oran_homelab.cli import main

DEMO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "dashboard")


def suite(store, sid):
    return next(s for s in history.suites(store.of_kind(db.REGISTER)) if s["id"] == sid)


class RealFuzzRun(unittest.TestCase):
    """fixtures/fuzz_real is the output of the nightly fuzz workflow's runner: 8 harnesses, ASan+UBSan, no findings."""

    def test_loads_as_a_passing_fuzz_run(self):
        s = suite(db.Store(os.path.join(os.path.dirname(DEMO), "fuzz_real")), "fuzz")
        self.assertEqual(len(s["runs"]), 1)
        self.assertTrue(s["runs"][0]["ok"])
        self.assertEqual(s["runs"][0]["metrics"]["failures"], 0)


class DemoData(unittest.TestCase):
    def setUp(self):
        self.store = db.Store(DEMO)

    def test_attach_regression_names_commits_and_same_commit_is_flaky(self):
        s = suite(self.store, "ci_attach")
        self.assertEqual([r["ok"] for r in s["runs"]], [True, True, False, False, True, True, False, True])
        reg = s["runs"][2]
        self.assertTrue(reg["regression"])
        self.assertEqual((reg["commits"]["from"][:3], reg["commits"]["to"][:3]), ("222", "333"))
        self.assertEqual(s["runs"][3]["regression"], [])           # still failing, not a new regression
        self.assertTrue(s["runs"][6]["flaky"])                      # result changed on the same commit
        self.assertIsNone(s["runs"][6]["commits"])
        self.assertFalse(s["latest_regression"])

    def test_soak_and_fuzz_flags(self):
        soak = suite(self.store, "soak")
        self.assertIn("attach success 100.0% to 85.0%", " ".join(soak["runs"][2]["regression"]))
        self.assertIn("median throughput", " ".join(soak["runs"][3]["regression"]))   # passes, but throughput fell by more than 30 percent
        fuzz = suite(self.store, "fuzz")
        self.assertIn("heap-buffer-overflow", " ".join(fuzz["runs"][2]["regression"]))

    def test_hardware_groups_changes_and_flapping(self):
        hw = history.hardware(self.store.of_kind(db.DOCTOR))
        groups = {g["id"]: g for g in hw["groups"]}
        self.assertEqual(groups["clock"]["status"], "FAIL")
        self.assertEqual(groups["host"]["status"], "WARN")
        lock = next(c for c in groups["clock"]["checks"] if c["name"] == "Clock lock")
        self.assertTrue(lock["flapping"])
        self.assertEqual(lock["history"], ["FAIL", "FAIL", "FAIL", "PASS", "FAIL", "PASS", "FAIL"])
        self.assertIsNotNone(lock["last_pass"])
        self.assertTrue(any(c["name"] == "Clock lock" and c["worse"] for c in hw["changes"]))
        self.assertNotIn("other", groups)  # every demo check is assigned to a group

    def test_bench_regression_per_phone(self):
        phones = {p["phone_model"]: p for p in history.bench(self.store.of_kind(db.BENCH))["phones"]}
        self.assertTrue(phones["Pixel 8"]["regression"])
        self.assertEqual(phones["Pixel 8"]["last_pass_commit"][:3], "444")
        self.assertFalse(phones["iPhone 15"]["regression"])

    def test_panels_roll_up(self):
        o = pn.build_registry(self.store.root).overview(self.store.context())
        self.assertEqual(o["plugin_errors"], [])
        lv = {p["id"]: p["status"]["level"] for p in o["panels"]}
        self.assertEqual(lv["hw-clock"], "fail")
        self.assertEqual(lv["hw-radio"], "ok")
        self.assertEqual(lv["tests-bench"], "warn")
        self.assertEqual(o["overall"], "fail")
        areas = {a["id"] for a in o["areas"] if a["panels"]}
        self.assertTrue({"radio", "clock", "core", "host", "tests"} <= areas)


class Record(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_validation(self):
        for bad in ({}, {"phone_model": "x", "result": "great"}, {"phone_model": "", "result": "pass"},
                    {"phone_model": "x", "result": "pass", "commit": "not-a-sha"}, {"phone_model": "x", "result": "pass", "notes": "n" * 5000}, []):
            with self.assertRaises(history.BenchError):
                history.validate_bench(bad)

    def test_record_then_read_back(self):
        rid = history.record_bench(self.tmp.name, {"phone_model": "Pixel 8 <b>", "result": "PASS", "notes": "ok", "commit": "ABCDEF1"})
        rid2 = history.record_bench(self.tmp.name, {"phone_model": "Pixel 8 <b>", "result": "fail"})
        self.assertNotEqual(rid, rid2)
        self.assertTrue(rid.startswith("bench/") and ".." not in rid)
        runs = db.Store(self.tmp.name).scan()
        self.assertEqual([r["kind"] for r in runs], [db.BENCH, db.BENCH])
        self.assertEqual({r["headline"]["result"] for r in runs}, {"pass", "fail"})

    def test_cli_bench(self):
        self.assertEqual(main(["bench", "--data", self.tmp.name, "--phone", "iPhone 15", "--result", "partial", "--notes", "no data", "--commit", "abc1234"]), 0)
        doc = json.load(open(os.path.join(self.tmp.name, "bench", os.listdir(os.path.join(self.tmp.name, "bench"))[0])))
        self.assertEqual((doc["phone_model"], doc["result"], doc["commit"]), ("iPhone 15", "partial", "abc1234"))
        with self.assertRaises(SystemExit):
            main(["bench", "--data", self.tmp.name, "--phone", "x"])


class Http(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.srv, _ = db.serve_in_thread(self.tmp.name)
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.host = f"127.0.0.1:{self.srv.server_address[1]}"

    def post(self, body, ctype="application/json", origin=None):
        h = {"Content-Type": ctype}
        if origin:
            h["Origin"] = origin
        req = urllib.request.Request(f"http://{self.host}/api/bench", data=json.dumps(body).encode(), headers=h, method="POST")
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_post_bench_and_read_in_api(self):
        code, j = self.post({"phone_model": "Pixel 8", "result": "pass", "notes": "<script>x</script>"}, origin=f"http://{self.host}")
        self.assertEqual(code, 201)
        with urllib.request.urlopen(f"http://{self.host}/api/tests") as r:
            d = json.loads(r.read())
        self.assertEqual(d["bench"]["phones"][0]["last_result"], "pass")
        with urllib.request.urlopen(f"http://{self.host}/api/overview") as r:
            self.assertEqual(json.loads(r.read())["panels"][0]["id"].split("-")[0] in ("hw", "tests"), True)

    def test_post_refusals(self):
        ok = {"phone_model": "Pixel 8", "result": "pass"}
        self.assertEqual(self.post(ok, origin="http://evil.example")[0], 403)
        self.assertEqual(self.post(ok, ctype="text/plain")[0], 415)
        self.assertEqual(self.post({"phone_model": "x", "result": "meh"})[0], 400)
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "bench")))


if __name__ == "__main__":
    unittest.main()
