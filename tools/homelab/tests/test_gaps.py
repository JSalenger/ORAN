import json
import os
import subprocess
import sys
import tempfile
import unittest
import urllib.request
from contextlib import redirect_stdout
from io import StringIO

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from oran_homelab import dashboard as db
from oran_homelab import gaps, panels
from oran_homelab.cli import main

REVISIT = """# Items to revisit

## Deferred on purpose

### Thing A (needs a bench)

<!-- tier: homelab -->
- **Gap:** it does not work, see [PR 1](https://github.com/JSalenger/ocudu/pull/1).

### Thing B

Plain text.

## Never run, or not run at scale

- **Hardware:** <!-- tier: blocker --> untested on a B210.
- **Soak test:** the soak was too slow.

## Known limits of recent work

- Multiple Entry PHR decodes every entry as Type 1 ([PR 4](https://x)).
"""


def item(id_, proto, kind, name, status, group="g", note=""):
    return {"id": id_, "protocol": proto, "kind": kind, "name": name, "status": status, "group": group, "note": note}


def scan(items, date, seed=None):
    d = {"source": {"commit": "abc", "branch": "dev", "date": date}, "items": items}
    if seed:
        d["seed_cross_check"] = seed
    return d


ITEMS = [
    item("ngap.init.paging", "ngap", "message", "paging", "implemented"),
    item("ngap.init.ho_request", "ngap", "message", "ho_request", "packed_unused"),
    item("ngap.init.broadcast_session_setup_request", "ngap", "message", "broadcast_session_setup_request", "packed_unused"),
    item("ngap.ie.init_ue_msg.a", "ngap", "ie", "init_ue_msg.a", "packed_unused", "init_ue_msg"),
    item("ngap.ie.init_ue_msg.b", "ngap", "ie", "init_ue_msg.b", "test_only", "init_ue_msg"),
    item("ngap.ie.init_ue_msg.c", "ngap", "ie", "init_ue_msg.c", "implemented", "init_ue_msg"),
    item("xnap.ie.x.y", "xnap", "ie", "x.y", "packed_unused", "x"),
    item("rrc.sib.sib9", "rrc", "sib", "sib9", "packed_unused", "SIB"),
    item("mac.dl.sp_csi", "mac", "mac_ce", "SP CSI", "missing", "DL-SCH"),
    item("nas.x", "nas", "nas_message", "x", "out_of_scope"),
]


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.addCleanup(self.tmp.cleanup)
        self.revisit = os.path.join(self.dir, "revisit.md")
        with open(self.revisit, "w") as f:
            f.write(REVISIT)

    def put(self, name, doc):
        with open(os.path.join(self.dir, name), "w") as f:
            json.dump(doc, f)


class SpecItems(unittest.TestCase):
    def setUp(self):
        self.rules = gaps.load_rules()
        self.by_id = {i["id"]: i for i in gaps.spec_items(scan(ITEMS, "2026-12-18T00:00:00+00:00"), self.rules)}

    def test_only_gaps_and_ie_clusters(self):
        self.assertNotIn("ngap/message/init.paging", self.by_id)
        self.assertFalse([k for k in self.by_id if k.startswith("nas/")])
        c = self.by_id["ngap/ie/init_ue_msg"]
        self.assertEqual((c["size"], c["counts"]), (2, {"packed_unused": 1, "test_only": 1}))

    def test_tiers(self):
        t = {k: v["tier"] for k, v in self.by_id.items()}
        self.assertEqual(t["ngap/message/init.ho_request"], "lab")
        self.assertEqual(t["ngap/message/init.broadcast_session_setup_request"], "niche")
        self.assertEqual(t["ngap/ie/init_ue_msg"], "homelab")
        self.assertEqual(t["xnap/ie/x"], "niche")
        self.assertEqual(t["rrc/sib/sib.sib9"], "lab")
        self.assertEqual(t["mac/mac_ce/dl.sp_csi"], "lab")

    def test_seed_promotes(self):
        seed = [{"scan_ids": ["ngap.init.ho_request"], "seed_status": "missing", "section": "4 Data path", "need": "handover"},
                {"scan_ids": ["mac.dl.sp_csi"], "seed_status": "missing", "section": "1 Cell discovery", "need": "csi"}]
        got = {i["id"]: i for i in gaps.spec_items(scan(ITEMS, "x", seed), self.rules)}
        self.assertEqual(got["ngap/message/init.ho_request"]["tier"], "blocker")
        self.assertEqual(got["mac/mac_ce/dl.sp_csi"]["tier"], "homelab")

    def test_every_rule_tier_exists(self):
        ids = {t["id"] for t in self.rules["tiers"]}
        self.assertTrue(all(r["tier"] in ids for r in self.rules["rules"]))


class Revisit(unittest.TestCase):
    def test_parse(self):
        its = {i["title"]: i for i in gaps.revisit_items(REVISIT)}
        self.assertEqual(its["Thing A (needs a bench)"]["tier"], "homelab")
        self.assertEqual(its["Thing A (needs a bench)"]["links"], ["https://github.com/JSalenger/ocudu/pull/1"])
        self.assertEqual(its["Thing B"]["tier"], "lab")
        self.assertEqual(its["Hardware"]["tier"], "blocker")
        self.assertEqual(its["Hardware"]["kind"], "unverified")
        self.assertEqual(its["Soak test"]["tier"], "homelab")
        self.assertEqual(its["Multiple Entry PHR decodes every entry as Type 1 (PR 4)"]["kind"], "limit")
        self.assertEqual(len({i["id"] for i in gaps.revisit_items(REVISIT)}), 5)

    def test_real_revisit_file_parses(self):
        if not os.path.isfile(gaps.DEFAULT_REVISIT):
            self.skipTest("docs/revisit.md not in this checkout")
        with open(gaps.DEFAULT_REVISIT) as f:
            its = gaps.revisit_items(f.read())
        self.assertGreaterEqual(len(its), 10)
        self.assertTrue(all(i["tier"] in {"blocker", "homelab", "lab", "later", "niche"} for i in its))


class Sources(unittest.TestCase):
    def test_register_and_doctor(self):
        reg = {"stopped_before": "rrc_setup_request", "hint": "phone never sent RRC", "signatures": {"sctp": {"count": 2, "hint": "h", "example": "e"}, "zero": {"count": 0}},
               "possible_spec_gaps": ["unsupported thing"], "failures": [{"kind": "crash", "component": "gnb", "detail": "boom", "count": 2}]}
        got = gaps.register_items(reg)
        self.assertEqual([i["tier"] for i in got], ["blocker", "homelab", "homelab", "blocker"])
        self.assertEqual(len({i["id"] for i in got}), 4)
        d = gaps.doctor_items({"results": [{"name": "UHD", "status": "FAIL", "msg": "m", "fix": "install"}, {"name": "USB", "status": "PASS"}, {"name": "NAT", "status": "WARN"}]})
        self.assertEqual([(i["id"], i["tier"]) for i in d], [("doctor/uhd", "blocker"), ("doctor/nat", "homelab")])


class Model(Fixture):
    def setUp(self):
        super().setUp()
        self.put("s1.json", scan(ITEMS, "2026-12-01T00:00:00+00:00"))
        self.put("s2.json", scan([i for i in ITEMS if i["id"] != "ngap.init.ho_request"], "2026-12-02T00:00:00+00:00"))

    def test_build_uses_newest_scan_and_orders_by_tier(self):
        m = gaps.build(self.dir, self.revisit)
        self.assertEqual(m["sources"]["scan"]["id"], "s2.json")
        self.assertNotIn("ngap/message/init.ho_request", [i["id"] for i in m["items"]])
        ranks = [{"blocker": 0, "homelab": 1, "lab": 2, "later": 3, "niche": 4}[i["tier"]] for i in m["items"]]
        self.assertEqual(ranks, sorted(ranks))
        self.assertEqual(m["tier_counts"]["blocker"]["items"], 1)

    def test_trend_across_scans(self):
        pts = gaps.trend(self.dir)
        self.assertEqual([p["id"] for p in pts], ["s1.json", "s2.json"])
        self.assertEqual(pts[0]["protocols"]["ngap"] - pts[1]["protocols"]["ngap"], 1)
        self.assertEqual(pts[0]["tiers"]["lab"] - pts[1]["tiers"]["lab"], 1)

    def test_issue_links(self):
        m = gaps.build(self.dir, self.revisit)
        it = next(i for i in m["items"] if i["id"] == "revisit/hardware")
        self.assertEqual(it["issue"]["state"], "none")
        self.assertTrue(it["issue"]["url"].startswith("https://github.com/JSalenger/ORAN/issues/new?title="))
        self.assertLess(len(it["issue"]["url"]), 2500)
        self.put("gap-issues.json", {"revisit/hardware": 42, "revisit/soak-test": "https://github.com/x/y/issues/7"})
        m = gaps.build(self.dir, self.revisit)
        urls = {i["id"]: i["issue"] for i in m["items"]}
        self.assertEqual(urls["revisit/hardware"], {"state": "linked", "url": "https://github.com/JSalenger/ORAN/issues/42"})
        self.assertEqual(urls["revisit/soak-test"]["url"], "https://github.com/x/y/issues/7")

    def test_create_issues_is_idempotent_and_stops_on_error(self):
        calls = []

        def fake(cmd, **kw):
            calls.append(cmd)
            n = len(calls)
            return subprocess.CompletedProcess(cmd, 0 if n < 3 else 1, f"https://github.com/JSalenger/ORAN/issues/{n}\n" if n < 3 else "", "boom")

        m = gaps.build(self.dir, self.revisit)
        made = gaps.create_issues(self.dir, m, "lab", 10, run=fake)
        self.assertEqual([bool(x.get("url")) for x in made], [True, True, False])
        self.assertEqual(len(gaps.issue_map(self.dir)), 2)
        self.assertTrue(any("title=[gap/blocker]" in a for a in calls[0]))
        calls.clear()
        m = gaps.build(self.dir, self.revisit)  # picks up the saved map, so the first two are skipped
        gaps.create_issues(self.dir, m, "blocker", 10, run=fake)
        self.assertEqual(len(calls), 0 if m["tier_counts"]["blocker"]["items"] <= 2 else 1)

    def test_snapshot_dedupes(self):
        self.assertIsNotNone(gaps.snapshot(self.dir, self.revisit))
        self.assertIsNone(gaps.snapshot(self.dir, self.revisit))
        self.put("s3.json", scan(ITEMS[:2], "2026-12-03T00:00:00+00:00"))
        self.assertIsNotNone(gaps.snapshot(self.dir, self.revisit))
        self.assertEqual(len(gaps.history(self.dir)), 2)

    def test_cli(self):
        out = StringIO()
        with redirect_stdout(out):
            rc = main(["gaps", "--data", self.dir, "--revisit", self.revisit, "--tier", "lab", "--json", os.path.join(self.dir, "out.model")])
        self.assertEqual(rc, 0)
        self.assertIn("== blocker", out.getvalue())
        self.assertIn("Hardware", out.getvalue())
        out = StringIO()
        with redirect_stdout(out):
            rc = main(["gaps", "issues", "--data", self.dir, "--revisit", self.revisit])
        self.assertIn("have no issue yet", out.getvalue())
        self.assertEqual(main(["gaps", "nope", "--data", self.dir, "--revisit", self.revisit]), 2)
        self.assertEqual(main(["gaps", "--data", os.path.join(self.dir, "missing")]), 2)

    def test_panel_plugin(self):
        os.environ["ORAN_REVISIT"] = self.revisit
        self.addCleanup(os.environ.pop, "ORAN_REVISIT", None)
        reg = panels.build_registry(self.dir)
        self.assertEqual(reg.errors, [])
        out = reg.evaluate(panels.Context(root=self.dir, runs=[]), with_view="spec-gaps")
        e = next(p for p in out if p["id"] == "spec-gaps")
        self.assertEqual((e["area"], e["status"]["level"]), ("spec", "warn"))
        self.assertEqual(e["status"]["metrics"][0], {"label": "blocker", "value": 1, "unit": "items"})
        kinds = [w["type"] for w in e["widgets"]]
        self.assertIn("series", kinds)
        self.assertTrue(any(c.get("href", "").startswith("https://") for w in e["widgets"] if w["type"] == "table" for r in w["rows"] for c in r if isinstance(c, dict)))


class Http(Fixture):
    def test_endpoints_and_autoupdate_stamp(self):
        self.put("s1.json", scan(ITEMS, "2026-12-01T00:00:00+00:00"))
        srv, _ = db.serve_in_thread(self.dir, self.revisit)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        base = f"http://127.0.0.1:{srv.server_address[1]}"

        def get(p):
            with urllib.request.urlopen(base + p) as r:
                return r.read()
        page = get("/gaps")
        self.assertIn(b"Missing features", page)
        self.assertNotIn(b"<script>", page)  # the dashboard CSP only allows scripts from /static/
        self.assertIn(b"/api/gaps", get("/static/gaps.js"))
        self.assertIn(b'href="/gaps"', get("/"))
        m = json.loads(get("/api/gaps"))
        self.assertEqual(m["sources"]["scan"]["id"], "s1.json")
        self.assertEqual(len(json.loads(get("/api/gaps/trend"))["points"]), 1)
        s1 = json.loads(get("/api/stamp"))["stamp"]
        self.put("s2.json", scan(ITEMS[:3], "2026-12-02T00:00:00+00:00"))
        self.assertNotEqual(json.loads(get("/api/stamp"))["stamp"], s1)
        self.assertEqual(json.loads(get("/api/gaps"))["sources"]["scan"]["id"], "s2.json")
        self.assertEqual(len(json.loads(get("/api/gaps/trend"))["points"]), 2)


if __name__ == "__main__":
    unittest.main()
