import json
import os
import sys
import tempfile
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from oran_homelab import dashboard as db
from oran_homelab.cli import main
from oran_homelab.trace import analyse, to_json

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_homelab import EXAMPLE, FakeHost  # noqa: E402


def spec(statuses, date="2026-12-18T00:00:00+00:00"):
    items = [{"id": f"rrc.{n}", "protocol": "rrc", "kind": "message", "name": n, "group": "g", "status": s, "note": ""} for n, s in statuses.items()]
    return {"source": {"commit": "abc", "branch": "dev", "date": date}, "items": items}


def register(lines):
    return json.loads(to_json(analyse(lines)))


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.addCleanup(self.tmp.cleanup)

    def put(self, name, doc):
        with open(os.path.join(self.dir, name), "w") as f:
            f.write(doc if isinstance(doc, str) else json.dumps(doc))


class Classify(Fixture):
    def test_kinds(self):
        self.assertEqual(db.classify(spec({"a": "implemented"})), db.SPEC)
        self.assertEqual(db.classify(register(["x"])), db.REGISTER)
        self.assertEqual(db.classify({"failures": []}), db.REGISTER)
        self.assertEqual(db.classify({"kind": "doctor", "results": []}), db.DOCTOR)
        self.assertIsNone(db.classify({"hello": 1}))
        self.assertIsNone(db.classify([1, 2]))

    def test_scan_skips_junk_and_orders_by_time(self):
        self.put("new.json", spec({"a": "implemented"}, "2026-12-19T00:00:00+00:00"))
        self.put("old.json", spec({"a": "missing"}, "2026-12-01T00:00:00+00:00"))
        self.put("broken.json", "{not json")
        self.put("other.json", {"x": 1})
        self.put("notes.txt", "hi")
        runs = db.Store(self.dir).scan()
        self.assertEqual([r["id"] for r in runs], ["old.json", "new.json"])
        self.assertEqual(runs[1]["headline"]["message_implemented_pct"], 100.0)

    def test_load_rejects_unscanned_ids(self):
        self.put("a.json", spec({"a": "implemented"}))
        st = db.Store(self.dir)
        self.assertIsNotNone(st.load("a.json"))
        self.assertIsNone(st.load("../a.json"))
        self.assertIsNone(st.load("/etc/passwd"))


class Diff(unittest.TestCase):
    def test_spec_status_change_and_delta(self):
        a = spec({"x": "packed_unused", "y": "implemented", "z": "missing"})
        b = spec({"x": "implemented", "y": "implemented", "w": "missing"})
        d = db.diff(db.SPEC, a, b)
        self.assertEqual([(c["id"], c["from"], c["to"]) for c in d["status_changes"]], [("rrc.x", "packed_unused", "implemented")])
        self.assertEqual([x["id"] for x in d["added"]], ["rrc.w"])
        self.assertEqual([x["id"] for x in d["removed"]], ["rrc.z"])
        self.assertEqual(d["rows"][0]["before"], 33.3)
        self.assertEqual(d["rows"][0]["after"], 66.7)

    def test_register_stage_signature_and_failure_changes(self):
        a = register(["NGSetupResponse", "NG Setup failed", "NG Setup failed"])
        b = register(["NGSetupResponse", "rrcSetupRequest", "Failed to create SCTP socket"])
        a["failures"] = [{"kind": "assert", "component": "gnb", "detail": "boom", "count": 1}]
        b["failures"] = [{"kind": "assert", "component": "gnb", "detail": "boom", "count": 3}, {"kind": "crash", "component": "gnb", "detail": "new"}]
        d = db.diff(db.REGISTER, a, b)
        self.assertEqual([s["id"] for s in d["stage_changes"]], ["rrc_setup_request"])
        sig = {s["id"]: (s["from"], s["to"]) for s in d["signature_changes"]}
        self.assertEqual(sig["ng_setup_failed"], (2, 0))
        self.assertEqual(sig["sctp_socket_failed"], (0, 1))
        self.assertEqual([f["detail"] for f in d["failures_new"]], ["new"])
        self.assertEqual(d["failures_count_changed"][0]["from"], 1)
        self.assertEqual(d["failures_resolved"], [])

    def test_doctor(self):
        a = {"kind": "doctor", "results": [{"name": "UHD", "status": "FAIL", "msg": "no"}, {"name": "USB", "status": "PASS", "msg": ""}]}
        b = {"kind": "doctor", "results": [{"name": "UHD", "status": "PASS", "msg": "ok"}, {"name": "NAT", "status": "WARN", "msg": "off"}]}
        d = db.diff(db.DOCTOR, a, b)
        self.assertEqual(d["changed"][0]["to"], "PASS")
        self.assertEqual(d["added"][0]["name"], "NAT")
        self.assertEqual(d["removed"][0]["name"], "USB")


class Http(Fixture):
    def setUp(self):
        super().setUp()
        self.put("s1.json", spec({"a": "missing"}, "2026-12-01T00:00:00+00:00"))
        self.put("s2.json", spec({"a": "implemented"}, "2026-12-02T00:00:00+00:00"))
        self.put("t1.json", register(["NGSetupResponse", "boom <script>alert(1)</script> unsupported thing"]))
        self.srv, _ = db.serve_in_thread(self.dir)
        self.addCleanup(self.srv.server_close)
        self.addCleanup(self.srv.shutdown)
        self.base = f"http://127.0.0.1:{self.srv.server_address[1]}"

    def get(self, path):
        try:
            with urllib.request.urlopen(self.base + path) as r:
                return r.status, r.headers, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read()

    def test_index_and_headers(self):
        code, h, body = self.get("/")
        self.assertEqual(code, 200)
        self.assertIn(b"ORAN diagnostics", body)
        self.assertIn("default-src 'self'", h["Content-Security-Policy"])

    def test_runs_run_diff_trend(self):
        runs = json.loads(self.get("/api/runs")[2])["runs"]
        self.assertEqual([r["id"] for r in runs], ["s1.json", "s2.json", "t1.json"])
        code, _, body = self.get("/api/run?id=t1.json")
        d = json.loads(body)
        self.assertEqual(code, 200)
        self.assertEqual(d["kind"], db.REGISTER)
        self.assertEqual(len(d["spec_gaps"]), 1)
        d = json.loads(self.get("/api/diff?a=s1.json&b=s2.json")[2])
        self.assertEqual(d["status_changes"][0]["to"], "implemented")
        pts = json.loads(self.get("/api/trend?kind=spec_coverage")[2])["points"]
        self.assertEqual([p["message_implemented_pct"] for p in pts], [0.0, 100.0])

    def test_errors(self):
        self.assertEqual(self.get("/api/run?id=nope.json")[0], 404)
        self.assertEqual(self.get("/api/run?id=../../etc/passwd")[0], 404)
        self.assertEqual(self.get("/api/diff?a=s1.json&b=t1.json")[0], 400)
        self.assertEqual(self.get("/nothing")[0], 404)


class Cli(Fixture):
    def test_dashboard_needs_existing_folder_but_no_config(self):
        self.assertEqual(main(["dashboard", "-c", "/nonexistent.toml", "--data", os.path.join(self.dir, "missing")]), 2)

    def test_doctor_json_written_by_cli_is_readable_by_dashboard(self):
        out = os.path.join(self.dir, "doctor.json")
        main(["doctor", "-c", EXAMPLE, "--json", out], host=FakeHost())
        runs = db.Store(self.dir).scan()
        self.assertEqual(runs[0]["kind"], db.DOCTOR)
        self.assertGreater(runs[0]["headline"]["fail"], 0)  # a bare FakeHost has no UHD, B210, etc.


if __name__ == "__main__":
    unittest.main()
