import io
import json
import os
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "soak"))

from oran_homelab import report as rep
from oran_homelab import schemas
from oran_homelab import trace as tr
from oran_homelab.cli import doctor_doc, main
from oran_homelab.config import Sim
from oran_homelab.doctor import Result
from oran_homelab.redact import Redactor

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
KEY = "00112233445566778899aabbccddeeff"
LOG = f"""2026-12-19T10:00:00 [NGAP] AMF 10.1.2.3:38412 connected, local fe80::1ff:fe23:4567:890a
2026-12-19T10:00:05 [RRC] UE imsi-001010000000001 attach ki={KEY} from 192.168.1.50
2026-12-19T10:00:06 [NAS] SUPI imsi-001010000000002 mac aa:bb:cc:dd:ee:ff
"""


class Redaction(unittest.TestCase):
    def test_identities_keys_and_addresses_go(self):
        r = Redactor()
        out = r.text(LOG)
        for leak in ("001010000000001", "001010000000002", KEY, "10.1.2.3", "192.168.1.50", "fe80::", "aa:bb:cc"):
            self.assertNotIn(leak, out)
        self.assertIn("12:34", r.text("at 12:34:56 now"))  # times are not IPv6

    def test_stable_placeholders(self):
        r = Redactor()
        self.assertEqual(r.text("10.0.0.1 10.0.0.2 10.0.0.1"), "IP-1 IP-2 IP-1")

    def test_loopback_and_versions_kept(self):
        self.assertEqual(Redactor().text("127.0.0.1 0.0.0.0 v24.10.1"), "127.0.0.1 0.0.0.0 v24.10.1")

    def test_config_literals(self):
        self.assertEqual(Redactor(["hunter22xx"]).text("pw hunter22xx"), "pw <REDACTED>")

    def test_nested_data(self):
        out = Redactor().data({"a": ["ip 10.9.9.9", {"b": "imsi 001010000000009"}], "n": 5})
        self.assertNotIn("10.9.9.9", json.dumps(out))
        self.assertEqual(out["n"], 5)


class Schemas(unittest.TestCase):
    def test_trace_and_doctor(self):
        trace_doc = json.loads(tr.to_json(tr.analyse(LOG.splitlines())))
        self.assertEqual(schemas.validate(trace_doc), [])
        self.assertEqual(schemas.validate(doctor_doc([Result("PASS", "x", "ok"), Result("FAIL", "y", "bad", "fix it")])), [])

    def test_committed_spec_scan(self):
        with open(os.path.join(REPO, "docs", "spec-coverage", "ocudu-dev.json")) as f:
            self.assertEqual(schemas.validate(json.load(f)), [])

    def test_soak_output(self):
        from oran_soak.register import Register
        reg = Register(duration_s=5.0, seed=1, ue_count=2, attach_attempts=2, attach_ok=1)
        reg.add("attach_failure", "ue1", 1.0, "no response", ue=1)
        self.assertEqual(schemas.validate(reg.to_dict(LOG.splitlines())), [])

    def test_problems_are_reported(self):
        bad = {"kind": "doctor", "schema_version": 1, "results": [{"status": "MAYBE", "name": "x", "msg": "y"}]}
        self.assertTrue(any("MAYBE" in p for p in schemas.validate(bad)))
        self.assertTrue(schemas.validate({"kind": "doctor", "schema_version": 1}))
        self.assertTrue(schemas.validate({"kind": "nope", "schema_version": 1}))
        self.assertTrue(schemas.validate({"kind": "doctor", "schema_version": 99}))

    def test_every_kind_has_a_schema_file(self):
        for k in schemas.KINDS:
            self.assertEqual(schemas.load_schema(k)["properties"]["kind"]["const"], k)


class Report(unittest.TestCase):
    def sections(self):
        return {"doctor": doctor_doc([Result("FAIL", "uhd", "no B210 at 10.0.0.9", "plug it in"), Result("PASS", "cpu", "ok")]),
                "trace": json.loads(tr.to_json(tr.analyse(LOG.splitlines())))}

    def test_archive_has_no_secrets(self):
        class Cfg:
            sims = [Sim("001010000000001", KEY, "f" * 32)]
        out = rep.build(self.sections(), {"0-gnb.log": LOG}, Cfg())
        blob = "\n".join(out["files"].values())
        for leak in ("001010000000001", KEY, "f" * 32, "10.1.2.3", "10.0.0.9", "192.168.1.50"):
            self.assertNotIn(leak, blob)
        self.assertEqual(schemas.validate(json.loads(out["files"]["manifest.json"])), [])
        self.assertEqual(out["manifest"]["sections"]["soak"]["status"], "missing")
        self.assertIn("Setup has failures", out["html"])
        self.assertIn("plug it in", out["html"])

    def test_levels_match_panel_levels(self):
        from oran_homelab import panels
        lv = rep.levels(self.sections())
        self.assertEqual(lv["doctor"], panels.FAIL)
        self.assertEqual(lv["trace"], panels.WARN)
        self.assertIn(lv["trace"], panels.LEVELS)

    def test_html_escapes_log_content(self):
        out = rep.build({}, {"0-x.log": "<script>alert(1)</script>"})
        self.assertNotIn("<script>alert", out["html"])

    def test_invalid_section_is_skipped_not_included(self):
        out = rep.build({"doctor": {"kind": "doctor", "schema_version": 1}}, {})
        self.assertEqual(out["manifest"]["sections"]["doctor"]["status"], "skipped")
        self.assertNotIn("doctor.json", out["files"])

    def test_no_redact_flag(self):
        out = rep.build({}, {"0-x.log": "10.1.2.3"}, redact=False)
        self.assertIn("10.1.2.3", out["files"]["logs/0-x.log"])
        self.assertIn("Not redacted", out["html"])


class ReportCli(unittest.TestCase):
    def test_end_to_end(self):
        with tempfile.TemporaryDirectory() as d:
            log = os.path.join(d, "gnb.log")
            with open(log, "w") as f:
                f.write(LOG)
            zp = os.path.join(d, "out", "r.zip")
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = main(["report", "-c", os.path.join(d, "missing.toml"), "--gnb-log", log, "--data", d, "--out", zp])
            self.assertEqual(rc, 0)
            with zipfile.ZipFile(zp) as z:
                names = z.namelist()
                self.assertIn("report.html", names)
                self.assertNotIn(KEY, z.read("logs/0-gnb.log").decode())
            self.assertTrue(os.path.exists(os.path.join(d, "out", "r.html")))

    def test_picks_newest_of_kind_from_data_dir(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "t.json"), "w") as f:
                json.dump(json.loads(tr.to_json(tr.analyse(LOG.splitlines()))), f)
            self.assertEqual(rep.newest_of_kind(d, "trace")["kind"], "trace")
            self.assertIsNone(rep.newest_of_kind(d, "soak"))

    def test_schema_command(self):
        buf = io.StringIO()
        with redirect_stdout(buf):
            self.assertEqual(main(["schema"]), 0)
            self.assertEqual(main(["schema", "doctor"]), 0)
        self.assertIn("spec_coverage", buf.getvalue())
        self.assertEqual(main(["schema", "bogus"]), 2)
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.json")
            with open(p, "w") as f:
                json.dump({"kind": "doctor", "schema_version": 1}, f)
            with redirect_stdout(io.StringIO()):
                self.assertEqual(main(["schema", "validate", p]), 1)


if __name__ == "__main__":
    unittest.main()
