import json
import os
import stat
import tempfile
import unittest

from oran_soak import fuzz_run

FAKE_OK = """#!/bin/sh
echo '#10 INITED cov: 12 ft: 30 corp: 1/1b'
echo 'stat::number_of_executed_units: 4242'
"""
FAKE_CRASH = """#!/bin/sh
for a in "$@"; do case "$a" in -artifact_prefix=*) p="${a#-artifact_prefix=}";; esac; done
printf 'x' > "${p}crash-abc"
echo '#5 NEW cov: 20 ft: 40'
echo "==1==ERROR: AddressSanitizer: heap-buffer-overflow"
echo "SUMMARY: AddressSanitizer: heap-buffer-overflow in f1ap_decode"
echo "artifact_prefix='${p}'; Test unit written to ${p}crash-abc"
echo 'stat::number_of_executed_units: 7'
exit 77
"""


def mk(d, name, body):
    p = os.path.join(d, name)
    open(p, "w").write(body)
    os.chmod(p, os.stat(p).st_mode | stat.S_IXUSR)


class FuzzRun(unittest.TestCase):
    def run_it(self, files):
        d = tempfile.mkdtemp()
        b = os.path.join(d, "b")
        os.makedirs(b)
        for n, body in files.items():
            mk(b, n, body)
        out = os.path.join(d, "out.json")
        rc = fuzz_run.main(["--build-dir", b, "--seconds", "1", "--out", out, "--crash-dir", d + "/c", "--log-dir", d + "/l", "--work-dir", d + "/w"])
        return rc, json.load(open(out)), d

    def test_clean_run(self):
        rc, doc, _ = self.run_it({"gtpu_pdu_fuzzer": FAKE_OK})
        self.assertEqual(rc, 0)
        self.assertEqual(doc["suite"], "fuzz")
        self.assertEqual(doc["failures"], [])
        t = doc["fuzz"]["targets"][0]
        self.assertEqual((t["execs"], t["coverage"]), (4242, 12))

    def test_crash_saved(self):
        rc, doc, d = self.run_it({"f1ap_pdu_decoder_fuzzer": FAKE_CRASH, "gtpu_pdu_fuzzer": FAKE_OK})
        self.assertEqual(rc, 1)
        self.assertEqual(len(doc["failures"]), 1)
        self.assertIn("heap-buffer-overflow", doc["failures"][0]["detail"])
        self.assertTrue(os.path.exists(os.path.join(d, "c", "f1ap_pdu_decoder_fuzzer-crash-abc")))


if __name__ == "__main__":
    unittest.main()
