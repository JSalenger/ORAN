import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pcapgen as g  # noqa: E402
from oran_homelab import ladder, ladder_svg, pcapread  # noqa: E402

T0 = 1797663132.0  # 2026-12-19T06:52:12Z
FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


def attach_records(upto=99):
    """NG/F1 setup, then one UE through registration, context setup and a PDU session; `upto` cuts the flow short."""
    ngap = [(T0 - 6, g.ngap(0, 21)), (T0 - 6, g.ngap(1, 21)),
            (T0 + 0.10, g.ngap(0, 15, ran=0)), (T0 + 0.12, g.ngap(0, 4, ran=0, amf=1)), (T0 + 0.20, g.ngap(0, 46, ran=0, amf=1)),
            (T0 + 0.40, g.ngap(0, 14, ran=0, amf=1)), (T0 + 0.60, g.ngap(1, 14, ran=0, amf=1)),
            (T0 + 0.80, g.ngap(0, 29, ran=0, amf=1)), (T0 + 1.00, g.ngap(1, 29, ran=0, amf=1))]
    f1 = [(T0 - 7, g.f1ap(0, 1)), (T0 - 7, g.f1ap(1, 1)), (T0 + 0.05, g.f1ap(0, 11, du=0)), (T0 + 0.06, g.f1ap(0, 12, cu=0, du=0)),
          (T0 + 0.50, g.f1ap(0, 5, cu=0, du=0)), (T0 + 0.55, g.f1ap(1, 5, cu=0, du=0))]
    return ngap[:upto], f1


class Pcap(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def path(self, name):
        return os.path.join(self.tmp.name, name)

    def test_decode_names_ids_and_outcomes(self):
        d = ladder.decode_pdu("ngap", g.pdu(0, 15, [g.uint_ie(85, 7, 2)]))
        self.assertEqual((d["name"], d["ids"]), ("InitialUEMessage", {"ran": 7}))
        d = ladder.decode_pdu("ngap", g.pdu(0, 4, [g.uint_ie(10, 2**33 + 5, 3), g.uint_ie(85, 300, 2)]))
        self.assertEqual(d["ids"], {"amf": 2**33 + 5, "ran": 300})
        self.assertEqual(ladder.decode_pdu("ngap", g.pdu(2, 21, []))["name"], "NGSetupFailure")
        self.assertEqual(ladder.decode_pdu("ngap", g.pdu(1, 14, []))["name"], "InitialContextSetupResponse")
        self.assertEqual(ladder.decode_pdu("f1ap", g.pdu(0, 11, [g.uint_ie(41, 3, 2)], shift=6))["name"], "InitialULRRCMessageTransfer")
        # Real OCUDU F1AP bytes: successfulOutcome is 0x40 (no extension bit), so this is a Response, not a Failure.
        self.assertEqual(ladder.decode_pdu("f1ap", g.pdu(1, 1, [], shift=6))["name"], "F1SetupResponse")
        self.assertEqual(ladder.decode_pdu("f1ap", g.pdu(2, 5, [], shift=6))["name"], "UEContextSetupFailure")
        self.assertEqual(ladder.decode_pdu("e1ap", g.pdu(0, 8, [g.uint_ie(2, 1, 2), g.uint_ie(3, 1, 2)]))["ids"], {"cp": 1, "up": 1})
        self.assertIsNone(ladder.decode_pdu("ngap", b"\xff\x00\x00"))
        self.assertIsNone(ladder.decode_pdu("ngap", b"\x00\x0f\x00\x40"))  # length beyond the data

    def test_read_export_pdu_pcap_and_truncated_tail(self):
        ng, _ = attach_records()
        p = self.path("ng.pcap")
        g.pcap_file(p, ng)
        with open(p, "ab") as f:
            f.write(b"\x01\x02\x03")  # a gNB killed mid-write leaves a torn record
        pk = pcapread.read_packets(p)
        self.assertEqual(len(pk), len(ng))
        self.assertEqual(pk[0].proto, "ngap")

    def test_full_attach_is_complete_and_linked_across_interfaces(self):
        ng, f1 = attach_records()
        a, b = self.path("ng.pcap"), self.path("f1.pcap")
        g.pcap_file(a, ng)
        g.pcap_file(b, f1)
        doc = ladder.build(pcaps=[a, b])
        self.assertEqual(doc["summary"]["ues"], 1)
        ue = doc["ues"][0]
        self.assertEqual(ue["outcome"], "complete", ue["why"])
        labels = [e["label"] for e in ue["events"]]
        self.assertIn("InitialULRRCMessageTransfer", labels)
        self.assertIn("PDUSessionResourceSetupResponse", labels)
        self.assertTrue(doc["ng_setup_ok"])
        self.assertTrue(any(s["inferred"] for s in ue["stages"]))  # RRC stages are inferred without a log
        first = next(e for e in ue["events"] if e["label"] == "InitialULRRCMessageTransfer")
        self.assertEqual((first["frm"], first["to"]), ("DU", "CU-CP"))
        ics = next(e for e in ue["events"] if e["label"] == "InitialContextSetupRequest")
        self.assertEqual((ics["frm"], ics["to"]), ("AMF", "CU-CP"))

    def test_attach_cut_short_flags_the_stage_and_cause(self):
        ng, f1 = attach_records(upto=5)  # no InitialContextSetup: AMF never answered the UL NAS
        a, b = self.path("ng.pcap"), self.path("f1.pcap")
        g.pcap_file(a, ng)
        g.pcap_file(b, f1[:4])
        doc = ladder.build(pcaps=[a, b])
        ue = doc["ues"][0]
        self.assertEqual(ue["outcome"], "failed")
        self.assertEqual(ue["stopped_before"], "ics_request")
        self.assertIn("Registration did not complete", " ".join(ue["why"]))
        self.assertIsNotNone(ue["fail_at"])
        self.assertIn("FAILED", ladder_svg.render_ue(doc, ue))

    def test_ng_setup_failure_is_a_setup_failure(self):
        p = self.path("ng.pcap")
        g.pcap_file(p, [(T0, g.ngap(0, 21)), (T0 + 0.01, g.ngap(2, 21))])
        doc = ladder.build(pcaps=[p])
        self.assertEqual(doc["setup_failures"][0]["signature"], "ng_setup_failed")
        self.assertEqual(doc["summary"]["failed"], 1)
        self.assertFalse(doc["ng_setup_ok"])

    def test_mac_only_random_access_is_not_a_ue(self):
        p, m = self.path("ng.pcap"), self.path("mac.pcap")
        g.pcap_file(p, [(T0, g.ngap(0, 15, ran=0)), (T0 + 0.1, g.ngap(0, 4, ran=0, amf=1))])
        stray = g.mac_frame(True, 0x0039, 8192, bytes([0x34, 1, 2, 3, 4, 5, 6]))
        g.pcap_file(m, [(T0 - 0.01, g.export_pdu("mac-nr-framed", stray)), (T0 + 30, g.export_pdu("mac-nr-framed", g.mac_frame(True, 0x003A, 8192, bytes([0x34, 1, 2, 3, 4, 5, 6]))))])
        doc = ladder.build(pcaps=[p, m])
        self.assertEqual(doc["summary"]["ues"], 1)
        self.assertEqual(sum(e["layer"] == "MAC" for e in doc["setup"]), 1)

    def test_two_ues_are_separate(self):
        recs = [(T0, g.ngap(0, 15, ran=0)), (T0 + 0.1, g.ngap(0, 15, ran=1)), (T0 + 0.2, g.ngap(0, 4, ran=1, amf=9))]
        p = self.path("ng.pcap")
        g.pcap_file(p, recs)
        doc = ladder.build(pcaps=[p])
        self.assertEqual([len([e for e in u["events"] if e["kind"] == "msg"]) for u in doc["ues"]], [1, 2])

    def test_duplicate_pdu_in_two_captures_is_shown_once(self):
        a, b = self.path("cu.pcap"), self.path("du.pcap")
        rec = (T0, g.f1ap(0, 11, du=0))
        g.pcap_file(a, [rec])
        g.pcap_file(b, [(T0 + 0.0005, rec[1])])
        doc = ladder.build(pcaps=[a, b])
        self.assertEqual(doc["ues"][0]["messages"], 1)

    def test_mac_msg3_and_contention_resolution(self):
        p = self.path("mac.pcap")
        msg3 = g.mac_frame(True, 0x4601, 1, bytes([0x34, 1, 2, 3, 4, 5, 6]))     # LCID 52: CCCH (48 bit)
        msg4 = g.mac_frame(False, 0x4601, 1, bytes([0x3E]) + bytes(6) + bytes([0x00, 0x02, 0xAA, 0xBB]))
        g.pcap_file(p, [(T0, g.export_pdu("mac-nr-framed", msg3)), (T0 + 0.01, g.export_pdu("mac-nr-framed", msg4))])
        ev = ladder.pcap_events(pcapread.read_packets(p))
        self.assertEqual([e["label"] for e in ev], ["Msg3 (CCCH SDU)", "Msg4 (contention resolution)"])
        self.assertEqual((ev[0]["frm"], ev[0]["to"]), ("UE", "DU"))

    def test_real_attach_log_gives_rrc_and_stages_without_pcaps(self):
        with open(os.path.join(FIX, "gnb_attach_ok.log")) as f:
            gnb = f.read().splitlines()
        with open(os.path.join(FIX, "core_attach_ok.log")) as f:
            core = f.read().splitlines()
        doc = ladder.build(gnb_log=gnb, core_logs=[core])
        self.assertEqual(doc["summary"]["ues"], 1, doc["summary"])
        ue = doc["ues"][0]
        self.assertEqual(ue["outcome"], "complete", ue["why"])
        self.assertTrue(any(e["label"] == "rrcSetupRequest" for e in ue["events"]))
        self.assertTrue(any(e["layer"] == "CORE" for e in ue["events"]))
        self.assertFalse(any(s["inferred"] for s in ue["stages"]))

    def test_failed_log_names_the_stage(self):
        with open(os.path.join(FIX, "gnb_attach_no_pdu_session.log")) as f:
            gnb = f.read().splitlines()
        doc = ladder.build(gnb_log=gnb)
        ue = doc["ues"][0]
        self.assertEqual(ue["outcome"], "failed")
        self.assertEqual(ue["stopped_before"], "pdu_session_setup_request")

    def test_log_in_other_timezone_is_aligned_to_the_pcap(self):
        ng, _ = attach_records()
        p = self.path("ng.pcap")
        g.pcap_file(p, ng)
        log = ["2026-12-19T01:52:06.000000 [NGAP    ] [I] Tx PDU: NGSetupRequest",
               "2026-12-19T01:52:12.100000 [NGAP    ] [I] Tx PDU ue=0 ran_ue=0: InitialUEMessage",
               "2026-12-19T01:52:12.200000 [RRC     ] [I] ue=0 c-rnti=0x4601: CCCH UL rrcSetupRequest"]
        doc = ladder.build(pcaps=[p], gnb_log=log)
        self.assertAlmostEqual(doc["clock_offset_s"], 5 * 3600, delta=1.0)
        self.assertEqual(doc["summary"]["ues"], 1)

    def test_svg_is_escaped(self):
        doc = {"lanes": ladder.LANES}
        ue = {"name": "UE <script>", "outcome": "failed", "why": ["x</text><script>alert(1)</script>"], "fail_at": 0,
              "events": [{"t": 0, "layer": "NOTE", "label": "<img onerror=1>", "frm": "AMF", "to": "AMF", "kind": "note"}]}
        svg = ladder_svg.render_ue(doc, ue)
        self.assertNotIn("<script", svg)
        self.assertNotIn("<img", svg)


if __name__ == "__main__":
    unittest.main()


class Surfaces(unittest.TestCase):
    """CLI, dashboard and panel plugin around a ladder document."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        ng, f1 = attach_records(upto=5)
        self.pcaps = [os.path.join(self.tmp.name, "ng.pcap"), os.path.join(self.tmp.name, "f1.pcap")]
        g.pcap_file(self.pcaps[0], ng)
        g.pcap_file(self.pcaps[1], f1[:4])

    def test_cli_writes_json_and_svg_and_exits_1_on_failure(self):
        from oran_homelab.cli import main
        import contextlib
        import io
        import json
        out = os.path.join(self.tmp.name, "ladder.json")
        svgs = os.path.join(self.tmp.name, "svg")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(["ladder", "--pcap", self.pcaps[0], "--pcap", self.pcaps[1], "--gnb-log", "/nonexistent", "--json", out, "--svg-dir", svgs])
        self.assertEqual(rc, 1)
        with open(out) as f:
            doc = json.load(f)
        self.assertEqual(doc["kind"], "attach_ladder")
        self.assertTrue(os.path.exists(os.path.join(svgs, "ue0.svg")))
        self.assertIn("FAILED", buf.getvalue())

    def test_dashboard_lists_run_and_serves_svg(self):
        import json
        import urllib.error
        import urllib.request
        from oran_homelab import dashboard
        runs = os.path.join(self.tmp.name, "runs")
        os.makedirs(runs)
        doc = ladder.build(pcaps=self.pcaps)
        doc["generated_at"] = "2026-12-19T00:00:00Z"
        with open(os.path.join(runs, "ladder.json"), "w") as f:
            json.dump(doc, f)
        srv, _ = dashboard.serve_in_thread(runs)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        got = json.load(urllib.request.urlopen(base + "/api/runs"))["runs"]
        self.assertEqual([r["kind"] for r in got], ["attach_ladder"])
        self.assertEqual(got[0]["headline"]["failed"], 1)
        detail = json.load(urllib.request.urlopen(base + "/api/run?id=ladder.json"))
        self.assertNotIn("events", detail["ues"][0])
        svg = urllib.request.urlopen(base + "/api/ladder.svg?id=ladder.json&ue=0")
        self.assertEqual(svg.headers["Content-Type"], "image/svg+xml")
        self.assertIn(b"<svg", svg.read())
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(base + "/api/ladder.svg?id=ladder.json&ue=9")

    def test_panel_plugin_reports_failure_and_widgets(self):
        from oran_homelab.panels import Run, build_registry
        reg = build_registry(self.tmp.name)
        panel = reg.get("attach-ladder")
        self.assertIsNotNone(panel, reg.errors)
        self.assertEqual(panel.status([]).level, "unknown")
        doc = ladder.build(pcaps=self.pcaps)
        run = Run("ladder.json", "2026-12-19T00:00:00Z", doc)
        self.assertTrue(panel.accepts(doc))
        st = panel.status([run])
        self.assertEqual(st.level, "fail")
        self.assertIn("Registration did not complete", st.summary)
        self.assertEqual([w["type"] for w in panel.view([run])], ["kv", "table", "image"])
