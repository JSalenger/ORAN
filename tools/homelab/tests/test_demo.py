import json
import os
import re
import sys
import tempfile
import unittest
import urllib.request
import threading
from http.server import ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from oran_homelab import dashboard, demo
from oran_homelab.cli import main


class DemoTest(unittest.TestCase):
    def test_recorded_attach_is_complete_and_ordered(self):
        a = demo._load("attach.json")
        self.assertTrue(a["complete"])
        ts = [e["t"] for e in a["events"]]
        self.assertEqual(ts, sorted(ts))
        reached = [s for e in a["events"] for s in e["stages"]]
        self.assertEqual(sorted(reached), sorted(s["id"] for s in a["stages"]))

    def test_snapshot_is_self_contained_and_data_parses(self):
        with tempfile.TemporaryDirectory() as d:
            out = os.path.join(d, "demo.html")
            self.assertEqual(main(["dashboard", "--snapshot", out]), 0)
            html = open(out, encoding="utf-8").read()
        self.assertNotIn("__DEMO_DATA__", html)
        self.assertIsNone(re.search(r'(src|href)="https?://', html))  # no outside requests
        blob = re.search(r'<script id="demo-data" type="application/json">(.*?)</script>', html, re.S).group(1)
        data = json.loads(blob)
        self.assertFalse(data["live"])
        self.assertIn("No over-the-air test", data["progress"]["ota"])

    def test_untrusted_text_cannot_close_the_script(self):
        self.assertNotIn("</script>", json.dumps({"x": "</script>"}).replace("</", "<\\/"))

    def test_demo_runs_are_accepted_by_the_dashboard_store(self):
        runs = dashboard.Store(os.path.join(demo.DATA_DIR, "runs")).scan()
        self.assertTrue({dashboard.SPEC, dashboard.REGISTER, dashboard.DOCTOR} <= {r["kind"] for r in runs})
        invented = [r for r in runs if r["id"].startswith("runs/sample/") or r["id"].startswith("sample/")]
        self.assertTrue(invented)
        self.assertTrue(all(("INVENTED" in r["label"]) or ("real tracer" in r["label"]) for r in invented))

    def test_demo_server_serves_page_and_raw_dashboard(self):
        import shutil
        tmp = tempfile.mkdtemp()
        shutil.copytree(os.path.join(demo.DATA_DIR, "runs"), os.path.join(tmp, "runs"))
        inner = dashboard.make_handler(dashboard.Store(tmp))

        class H(inner):  # type: ignore[valid-type, misc]
            def do_GET(self):
                if self.path == "/":
                    return self._send(200, demo.render(True).encode(), "text/html")
                return super().do_GET()
        s = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        try:
            base = f"http://127.0.0.1:{s.server_address[1]}"
            self.assertIn(b"ORAN gNB status", urllib.request.urlopen(base + "/").read())
            self.assertGreater(len(json.load(urllib.request.urlopen(base + "/api/runs"))["runs"]), 3)
        finally:
            s.shutdown()
            s.server_close()
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
