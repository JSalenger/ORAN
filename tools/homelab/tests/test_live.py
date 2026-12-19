import json
import os
import sys
import tempfile
import unittest
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from oran_homelab import dashboard as db
from oran_homelab.live import Monitor, Tailer
from oran_homelab.live_panel import LivePanel

FIX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


def lines(name):
    with open(os.path.join(FIX, name), encoding="utf-8") as f:
        return f.read().splitlines()


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def snap_active(mon):
    return {a["key"] for a in mon.snapshot()["alerts"] if a["active"]}


class LogState(unittest.TestCase):
    def test_full_attach_reaches_connected(self):
        mon = Monitor()
        for ln in lines("gnb_attach_ok.log"):
            mon.feed_log(ln)
        s = mon.snapshot()
        self.assertTrue(s["gnb"]["ng_setup"])
        self.assertEqual(len(s["ues"]), 1)
        ue = s["ues"][0]
        self.assertEqual((ue["ue"], ue["rnti"], ue["state"], ue["pdu_session"]), (0, 0x4601, "connected", True))
        self.assertGreaterEqual(ue["nas_msgs"], 3)
        texts = [e["text"] for e in s["events"] if e["kind"] == "attach"]
        self.assertEqual(texts[0], "RRC setup request")
        self.assertIn("PDU session up, data path ready", texts)

    def test_no_pdu_session_releases_and_alerts(self):
        mon = Monitor()
        for ln in lines("gnb_attach_no_pdu_session.log"):
            mon.feed_log(ln)
        s = mon.snapshot()
        self.assertEqual(s["ues"][0]["state"], "released")
        self.assertFalse(s["ues"][0]["pdu_session"])
        self.assertIn("ue0:no_pdu", snap_active(mon))

    def test_failure_logs_raise_signature_alerts_and_link_down(self):
        mon = Monitor()
        for ln in lines("gnb_zmq_no_amf.log"):
            mon.feed_log(ln)
        self.assertIs(mon.snapshot()["gnb"]["ng_setup"], False)
        self.assertIn("sig:sctp_socket_failed", snap_active(mon))

    def test_new_attach_on_reused_index_starts_over(self):
        mon = Monitor()
        for ln in lines("gnb_attach_no_pdu_session.log"):
            mon.feed_log(ln)
        mon.feed_log("2026-12-19T06:09:00.000000 [RRC     ] [I] ue=0 c-rnti=0x4602: CCCH UL rrcSetupRequest")
        ue = mon.snapshot()["ues"][0]
        self.assertEqual((ue["state"], ue["rnti"]), ("rrc_connecting", 0x4602))

    def test_late_duplicate_line_does_not_move_state_back(self):
        mon = Monitor()
        for ln in lines("gnb_attach_ok.log"):
            mon.feed_log(ln)
        mon.feed_log("2026-12-19T06:52:14.000000 [RRC     ] [I] ue=0 c-rnti=0x4601: DCCH UL rrcSetupComplete")
        self.assertEqual(mon.snapshot()["ues"][0]["state"], "connected")

    def test_stuck_ue_alert_uses_clock(self):
        clk = FakeClock()
        mon = Monitor(clock=clk)
        mon.feed_log("2026-12-19T06:52:12.881958 [RRC     ] [I] ue=3 c-rnti=0x4601: CCCH UL rrcSetupRequest")
        self.assertNotIn("ue3:stuck", snap_active(mon))
        clk.t = 11
        self.assertIn("ue3:stuck", snap_active(mon))
        mon.feed_log("2026-12-19T06:52:25.000000 [RRC     ] [I] ue=3 c-rnti=0x4601: DCCH UL rrcSetupComplete")
        self.assertNotIn("ue3:stuck", snap_active(mon))

    def test_events_since(self):
        mon = Monitor()
        for ln in lines("gnb_attach_ok.log"):
            mon.feed_log(ln)
        s = mon.snapshot()
        self.assertEqual(mon.snapshot(since=s["seq"])["events"], [])
        self.assertEqual(len(mon.snapshot(since=s["seq"] - 1)["events"]), 1)


class Metrics(unittest.TestCase):
    def feed(self, mon, n=None):
        for ln in lines("gnb_metrics_degrading.jsonl")[:n]:
            self.assertTrue(mon.feed_metrics_line(ln))

    def test_healthy_period_has_no_alerts_and_numbers(self):
        mon = Monitor()
        self.feed(mon, 6)
        s = mon.snapshot()
        m = s["ues"][0]["metrics"]
        self.assertEqual(s["ues"][0]["state"], "connected")  # metrics-only UE: attached before the monitor started
        self.assertEqual((m["snr"], m["rsrp"], m["cqi"]), (24.5, -45.0, 15))
        self.assertAlmostEqual(m["dl_bler"], 4.8, places=1)
        self.assertEqual(s["totals"]["dl_brate"], 18e6)
        self.assertEqual(snap_active(mon), set())

    def test_degradation_raises_alerts_then_clears(self):
        mon = Monitor()
        self.feed(mon)
        active = snap_active(mon)
        for key in ("ue0:dl_bler", "ue0:ul_bler", "ue0:snr", "ue0:rsrp", "ue0:cqi", "cell1:msg3_nof_nok", "cell1:error_indication_count"):
            self.assertIn(key, active)
        sev = {a["key"]: a["severity"] for a in mon.snapshot()["alerts"]}
        self.assertEqual(sev["ue0:snr"], "bad")
        self.assertEqual(sev["ue0:dl_bler"], "bad")
        # a good report afterwards clears the per-UE alerts and keeps the history of them
        mon.feed_metrics_line(lines("gnb_metrics_degrading.jsonl")[0])
        self.assertNotIn("ue0:snr", snap_active(mon))
        self.assertTrue(any(e["kind"] == "alert_cleared" for e in mon.snapshot()["events"]))
        self.assertEqual(len(mon.snapshot()["ues"][0]["hist"]["dl_brate"]), 11)

    def test_counters_alert_only_on_growth(self):
        mon = Monitor()
        report = json.loads(lines("gnb_metrics_degrading.jsonl")[9])  # error_indication_count already 5 in the very first report we see
        mon.feed_metrics(report)
        self.assertNotIn("cell1:error_indication_count", snap_active(mon))
        report["cells"][0]["cell_metrics"]["error_indication_count"] = 9
        mon.feed_metrics(report)
        self.assertIn("cell1:error_indication_count", snap_active(mon))

    def test_cell_alert_clears_after_quiet_period(self):
        clk = FakeClock()
        mon = Monitor(clock=clk)
        self.feed(mon)
        self.assertIn("cell1:error_indication_count", snap_active(mon))
        clk.t = 31
        self.assertNotIn("cell1:error_indication_count", snap_active(mon))

    def test_wrapped_report_log_prefix_and_junk(self):
        mon = Monitor()
        inner = json.loads(lines("gnb_metrics_degrading.jsonl")[0])
        self.assertTrue(mon.feed_metrics_line("2026-12-19T06:00:00 [METRICS] " + json.dumps({"du": {"scheduler": inner}})))
        self.assertFalse(mon.feed_metrics_line("not json"))
        self.assertFalse(mon.feed_metrics_line('{"rlc": {"x": 1}}'))
        self.assertEqual(len(mon.snapshot()["ues"]), 1)

    def test_clamped_rsrp_means_no_measurement(self):
        mon = Monitor()
        r = json.loads(lines("gnb_metrics_degrading.jsonl")[0])
        r["cells"][0]["ue_list"][0]["pusch_rsrp_db"] = -99.9000015258789
        mon.feed_metrics(r)
        self.assertIsNone(mon.snapshot()["ues"][0]["metrics"]["rsrp"])
        self.assertNotIn("ue0:rsrp", snap_active(mon))

    def test_small_samples_give_no_bler(self):
        mon = Monitor()
        r = json.loads(lines("gnb_metrics_degrading.jsonl")[0])
        r["cells"][0]["ue_list"][0].update(dl_nof_ok=1, dl_nof_nok=2)
        mon.feed_metrics(r)
        self.assertIsNone(mon.snapshot()["ues"][0]["metrics"]["dl_bler"])

    def test_metrics_stale_while_log_alive(self):
        clk = FakeClock()
        mon = Monitor(clock=clk)
        mon.feed_metrics_line(lines("gnb_metrics_degrading.jsonl")[0])
        clk.t = 6
        mon.feed_log("2026-12-19T06:52:00.000000 [NGAP    ] [I] Tx PDU: NGReset")
        self.assertIn("metrics_stale", snap_active(mon))
        mon.feed_metrics_line(lines("gnb_metrics_degrading.jsonl")[1])
        self.assertNotIn("metrics_stale", snap_active(mon))


class TailerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = os.path.join(self.tmp.name, "gnb.log")
        self.got = []

    def write(self, text, mode="a"):
        with open(self.path, mode) as f:
            f.write(text)

    def test_live_starts_at_end_and_buffers_partial_lines(self):
        self.write("old\n")
        t = Tailer(self.path, self.got.append)
        t.poll_once()
        self.write("one\ntw")
        t.poll_once()
        self.assertEqual(self.got, ["one"])
        self.write("o\n")
        t.poll_once()
        self.assertEqual(self.got, ["one", "two"])

    def test_waits_for_missing_file_and_replay_reads_from_start(self):
        t = Tailer(self.path, self.got.append, from_start=True)
        self.assertEqual(t.poll_once(), 0)
        self.write("a\nb\n")
        t.poll_once()
        self.assertEqual(self.got, ["a", "b"])

    def test_truncation_and_replacement(self):
        self.write("a\nb\n")
        t = Tailer(self.path, self.got.append, from_start=True)
        t.poll_once()
        self.write("c\n", "w")  # truncated and rewritten
        t.poll_once()
        os.replace(self._tmp("d\ne\n"), self.path)  # rotated: new inode
        t.poll_once()
        self.assertEqual(self.got, ["a", "b", "c", "d", "e"])

    def _tmp(self, text):
        p = os.path.join(self.tmp.name, "new")
        with open(p, "w") as f:
            f.write(text)
        return p


class Http(unittest.TestCase):
    def test_replay_of_fixtures_served_over_http(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        panel = LivePanel.from_files(os.path.join(FIX, "gnb_attach_ok.log"), os.path.join(FIX, "gnb_metrics_degrading.jsonl"), replay=True)
        self.addCleanup(panel.close)  # also clears live_panel.ACTIVE
        srv, _ = db.serve_in_thread(tmp.name, routes=[panel])
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        import time
        for _ in range(50):
            d = json.load(urllib.request.urlopen(base + "/api/live"))
            if d["gnb"]["metrics_reports"] == 10 and d["gnb"]["ng_setup"]:
                break
            time.sleep(0.1)
        self.assertEqual(d["gnb"]["metrics_reports"], 10)
        self.assertEqual(d["ues"][0]["rnti"], 0x4601)
        self.assertTrue(any(a["key"] == "ue0:snr" and a["active"] for a in d["alerts"]))
        html = urllib.request.urlopen(base + "/live").read().decode()
        self.assertIn("ORAN live gNB", html)
        self.assertIn("textContent", urllib.request.urlopen(base + "/static/live.js").read().decode())
        self.assertNotIn("<script>", html)  # the dashboard's CSP only allows scripts from /static

    def test_without_live_panel_routes_are_404(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        srv, _ = db.serve_in_thread(tmp.name)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        with self.assertRaises(urllib.error.HTTPError) as cm:
            urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/api/live")
        self.assertEqual(cm.exception.code, 404)


class FakeGnbServer:
    """A tiny WebSocket server that behaves like OCUDU's remote-control server for the metrics feed."""

    def __init__(self, messages, ping=True):
        import socket
        self.messages, self.ping, self.subscribed = messages, ping, None
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(1)
        self.port = self.srv.getsockname()[1]
        import threading
        self.t = threading.Thread(target=self.run, daemon=True)
        self.t.start()

    def run(self):
        import base64
        import hashlib
        from oran_homelab import wsclient as w
        conn, _ = self.srv.accept()
        req = b""
        while b"\r\n\r\n" not in req:
            req += conn.recv(1024)
        key = [ln.split(b": ")[1] for ln in req.split(b"\r\n") if ln.lower().startswith(b"sec-websocket-key")][0]
        acc = base64.b64encode(hashlib.sha1(key + w.GUID).digest())
        conn.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: " + acc + b"\r\n\r\n")
        _, op, data = w.read_frame(conn)
        self.subscribed = json.loads(data)
        if self.ping:
            conn.sendall(w.encode_frame(0x9, b"hi", mask=False))
            w.read_frame(conn)  # the pong
        for m in self.messages:
            data = m.encode()
            if len(data) > 200:  # send big ones fragmented, the way a server may
                conn.sendall(bytes([0x01, len(data[:100])]) + data[:100] + bytes([0x80, 126]) + len(data[100:]).to_bytes(2, "big") + data[100:])
            else:
                conn.sendall(w.encode_frame(0x1, data, mask=False))
        self.conn = conn


class WebSocketFeed(unittest.TestCase):
    def test_subscribe_receive_fragmented_and_indented_messages(self):
        from oran_homelab.live import start_live
        rep = json.loads(lines("gnb_metrics_degrading.jsonl")[0])
        du = {"timestamp": "2026-12-19T06:00:00", "du": {"du_high": {"f1ap": {"connected": False}}}}
        srv = FakeGnbServer([json.dumps(du, indent=2), json.dumps(rep, indent=4)])
        mon, feeds = start_live(None, None, metrics_ws=("127.0.0.1", srv.port))
        self.addCleanup(lambda: [f.stop() for f in feeds])
        import time
        for _ in range(50):
            if mon.snapshot()["gnb"]["metrics_reports"] and mon.snapshot()["gnb"]["f1_up"] is False:
                break
            time.sleep(0.1)
        s = mon.snapshot()
        self.assertEqual(srv.subscribed, {"cmd": "metrics_subscribe"})
        self.assertIs(s["gnb"]["f1_up"], False)
        self.assertIn("f1_down", snap_active(mon))
        self.assertEqual(s["ues"][0]["metrics"]["snr"], 24.5)
        self.assertEqual(s["gnb"]["feed"], "connected")

    def test_refused_connection_is_reported_not_raised(self):
        import socket
        from oran_homelab.live import start_live
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        mon, feeds = start_live(None, None, metrics_ws=("127.0.0.1", port))
        self.addCleanup(lambda: [f.stop() for f in feeds])
        import time
        for _ in range(30):
            if mon.snapshot()["gnb"]["feed"]:
                break
            time.sleep(0.1)
        self.assertTrue(mon.snapshot()["gnb"]["feed"].startswith("not connected"))


class RealCapture(unittest.TestCase):
    """gnb_metrics_ci_attach.jsonl was recorded from the real gNB over its WebSocket in the CI attach job (ZMQ radio, one srsUE)."""

    def test_real_gnb_reports_parse_and_ping_traffic_shows(self):
        mon = Monitor()
        raw = lines("gnb_metrics_ci_attach.jsonl")
        accepted = [mon.feed_metrics_line(ln) for ln in raw]
        self.assertFalse(accepted[0])  # the metrics_subscribe acknowledgement is not a report
        s = mon.snapshot()
        self.assertIs(s["gnb"]["f1_up"], True)
        self.assertEqual(s["gnb"]["metrics_reports"], 12)
        u = s["ues"][0]
        self.assertEqual((u["ue"], u["rnti"], u["state"]), (0, 0x4601, "connected"))
        self.assertGreater(u["metrics"]["ul_brate"], 0)
        self.assertEqual(u["metrics"]["cqi"], 15)
        self.assertEqual(snap_active(mon), set())  # a healthy virtual-radio attach raises no alerts from metrics

    def test_idle_period_has_no_rsrp_and_no_false_alert(self):
        mon = Monitor()
        idle = next(json.loads(ln) for ln in lines("gnb_metrics_ci_attach.jsonl") if '"pusch_rsrp_db":-99.9' in ln.replace(" ", ""))
        mon.feed_metrics(idle)
        m = mon.snapshot()["ues"][0]["metrics"]
        self.assertIsNone(m["rsrp"])
        self.assertIsNone(m["snr"])
        self.assertEqual(snap_active(mon), set())


class Summary(unittest.TestCase):
    def test_live_summary_command(self):
        import contextlib
        import io
        from oran_homelab.cli import main
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = main(["live-summary", "--gnb-log", os.path.join(FIX, "gnb_attach_ok.log"), "--metrics-json", os.path.join(FIX, "gnb_metrics_degrading.jsonl")])
        self.assertEqual(rc, 0)
        out = buf.getvalue()
        self.assertIn("AMF link: True", out)
        self.assertIn("UE 0 rnti=0x4601 state=connected pdu_session=True", out)
        self.assertIn("[bad] UE 0 uplink SNR low", out)


class Plugin(unittest.TestCase):
    def test_overview_panel_levels(self):
        from oran_homelab import live_panel, panels
        reg = panels.build_registry(tempfile.mkdtemp())
        self.assertEqual(reg.errors, [])
        ctx = lambda: panels.Context(root="", runs=[])  # noqa: E731
        by_id = lambda: {p["id"]: p for p in reg.evaluate(ctx())}  # noqa: E731
        self.assertEqual(by_id()["live-gnb"]["status"]["level"], "unknown")
        mon = Monitor()
        live_panel.ACTIVE = mon
        self.addCleanup(setattr, live_panel, "ACTIVE", None)
        for ln in lines("gnb_attach_ok.log"):
            mon.feed_log(ln)
        self.assertEqual(by_id()["live-gnb"]["status"]["level"], "warn")  # the attach worked, but the log has an [E] line (stdin handler)
        mon2 = Monitor()
        live_panel.ACTIVE = mon2
        mon2.feed_log("2026-12-19T06:52:12.881958 [RRC     ] [I] ue=0 c-rnti=0x4601: CCCH UL rrcSetupRequest")
        mon2.feed_log('2026-12-19T06:52:13.359654 [NGAP    ] [I] ue=0 ran_ue=0 amf_ue=1: "PDU Session Resource Setup Procedure" finished successfully')
        st = by_id()["live-gnb"]["status"]
        self.assertEqual((st["level"], st["metrics"][0]["value"]), ("ok", 1))
        ev = next(p for p in reg.evaluate(ctx(), with_view="live-gnb") if p["id"] == "live-gnb")
        self.assertEqual([w["type"] for w in ev["widgets"]], ["text", "table", "table", "list"])
        live_panel.ACTIVE = Monitor()
        for ln in lines("gnb_zmq_no_amf.log"):
            live_panel.ACTIVE.feed_log(ln)
        self.assertEqual(by_id()["live-gnb"]["status"]["level"], "fail")


if __name__ == "__main__":
    unittest.main()
