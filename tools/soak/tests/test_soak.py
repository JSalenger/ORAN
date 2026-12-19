import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

from oran_soak.churn import schedule
from oran_soak.cli import main


class SoakTest(unittest.TestCase):
    def test_schedule_deterministic_and_alternating(self):
        a, b = schedule(4, 300, 7), schedule(4, 300, 7)
        self.assertEqual(a, b)
        for ue in range(4):
            acts = [e.action for e in a if e.ue == ue]
            self.assertEqual(acts[0], "attach")
            self.assertTrue(all(x != y for x, y in zip(acts, acts[1:])))

    def run_mock(self, extra=""):
        d = tempfile.mkdtemp()
        sc = os.path.join(d, "s.toml")
        open(sc, "w").write('backend = "mock"\n[mock]\nseed = 3\nattach_fail_rate = 0.3\n' + extra)
        out = os.path.join(d, "r.json")
        rc = main([sc, "--ues", "8", "--duration", "300", "--time-scale", "200", "--traffic-every", "5", "--json", out])
        return rc, json.load(open(out))

    def test_register_shape_matches_tracer(self):
        rc, r = self.run_mock()
        self.assertEqual(rc, 1)
        for k in ("complete", "furthest_stage", "stages", "signatures", "possible_spec_gaps", "recent_errors", "failures", "soak"):
            self.assertIn(k, r)
        self.assertGreater(r["soak"]["attach_attempts"], 0)
        self.assertIn("registration_reject", r["signatures"])
        self.assertTrue(any(f["kind"] == "attach_failure" for f in r["failures"]))

    def test_crash_detected_and_stops(self):
        rc, r = self.run_mock("crash_after_attaches = 5\n")
        kinds = {f["kind"] for f in r["failures"]}
        self.assertIn("crash", kinds)
        self.assertIn("assert", kinds)
        self.assertLess(r["soak"]["duration_s"], 300)


class FuzzImportTest(unittest.TestCase):
    def test_parse_and_merge(self):
        from oran_soak import fuzz
        d = tempfile.mkdtemp()
        log = os.path.join(d, "ngap_pdu_decoder_fuzzer.log")
        open(log, "w").write("==1==ERROR: AddressSanitizer: heap-buffer-overflow\nSUMMARY: AddressSanitizer: heap-buffer-overflow "
                             "foo.cpp:12 in decode\nartifact_prefix='./'; Test unit written to ./crash-abc\n")
        found = fuzz.parse_log(log)
        self.assertEqual(found[0]["component"], "ngap_pdu_decoder_fuzzer")
        self.assertEqual(found[0]["artifact"], "./crash-abc")
        reg = fuzz.merge(fuzz.merge({"failures": []}, found), found)
        self.assertEqual(reg["failures"][0]["count"], 2)


if __name__ == "__main__":
    unittest.main()
