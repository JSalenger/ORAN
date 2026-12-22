import os
import sys
import threading
import time
import unittest

try:
    import numpy as np
    import zmq
except ImportError:  # the broker needs numpy and pyzmq (pip install numpy pyzmq)
    raise unittest.SkipTest("numpy and pyzmq are required for the ZMQ broker tests") from None

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)

from oran_soak.backends import ProcessBackend
from oran_soak.zmq_broker import Broker, UEPort, main

N = 64  # samples per block
LO = "tcp://127.0.0.1:*"


class FakeRep:
    """The REP side of a ZMQ radio: answers every request with the next block from `gen`."""

    def __init__(self, ctx, gen):
        self.sock = ctx.socket(zmq.REP)
        self.sock.setsockopt(zmq.LINGER, 0)
        self.sock.bind(LO)
        self.endpoint = self.sock.getsockopt(zmq.LAST_ENDPOINT).decode()
        self.stop = False
        self.t = threading.Thread(target=self.run, args=(gen,), daemon=True)
        self.t.start()

    def run(self, gen):
        while not self.stop:
            if self.sock.poll(100):
                self.sock.recv()
                self.sock.send(next(gen).tobytes())

    def close(self):
        self.stop = True
        self.t.join(2)
        self.sock.close()


def const(v):
    while True:
        yield np.full(N, v, np.complex64)


def counter():
    k = 0
    while True:
        k += 1
        yield np.full(N, k, np.complex64)


class Puller:
    """The REQ side of a ZMQ radio, like a UE rx or the gNB rx."""

    def __init__(self, ctx, endpoint):
        self.sock = ctx.socket(zmq.REQ)
        self.sock.setsockopt(zmq.LINGER, 0)
        self.sock.setsockopt(zmq.RCVTIMEO, 5000)
        self.sock.connect(endpoint)

    def block(self):
        self.sock.send(b"\0")
        return np.frombuffer(self.sock.recv(), np.complex64)


class BrokerTest(unittest.TestCase):
    def setUp(self):
        self.ctx = zmq.Context()
        self.fakes, self.broker = [], None

    def tearDown(self):
        if self.broker:
            self.broker.stop()
        for f in self.fakes:
            f.close()
        self.ctx.destroy(linger=0)

    def make(self, pathloss=(0.0, 0.0), ul_gen=(1j, 2j), idle_s=2.0, ul_wait_s=0.5):
        gnb_tx = FakeRep(self.ctx, counter())
        ue_tx = [FakeRep(self.ctx, const(v)) for v in ul_gen]
        self.fakes += [gnb_tx] + ue_tx
        ues = [UEPort("tcp://127.0.0.1:*", ue_tx[i].endpoint, pathloss[i], pathloss[i]) for i in range(len(ul_gen))]
        self.broker = Broker(gnb_tx.endpoint, LO, ues, block_samples=N, idle_s=idle_s, ul_wait_s=ul_wait_s, log=lambda m: None).start()
        self.gnb_rx = Puller(self.ctx, self.broker.gnb_rx_endpoint)
        self.ue_rx = [Puller(self.ctx, u.rx_endpoint) for u in ues]

    def ul_until(self, expected, limit=3000):
        """The uplink is aligned to UE time: silence until the gNB's uplink position reaches each UE's first DL sample."""
        out = None
        for _ in range(limit):
            out = self.gnb_rx.block()
            if np.allclose(out, expected, atol=1e-4):
                return out
        self.fail(f"the uplink never reached {expected}, last block starts with {out[0]}")

    def test_uplink_is_aligned_to_the_ue_downlink_start(self):
        gnb_tx = FakeRep(self.ctx, counter())
        counter_ul = FakeRep(self.ctx, counter())  # UE uplink block j carries the value j + 1
        self.fakes += [gnb_tx, counter_ul]
        ue = UEPort("tcp://127.0.0.1:*", counter_ul.endpoint)
        self.broker = Broker(gnb_tx.endpoint, LO, [ue], block_samples=N, log=lambda m: None).start()
        self.gnb_rx = Puller(self.ctx, self.broker.gnb_rx_endpoint)
        ue_rx = Puller(self.ctx, ue.rx_endpoint)
        time.sleep(0.3)  # the gNB downlink runs ahead before the UE joins
        first = ue_rx.block()[0].real  # downlink block k carries the value k
        d0_blocks = ue.d0 // N
        self.assertEqual(d0_blocks + 1, first)
        for m in range(d0_blocks + 5):
            out = self.gnb_rx.block()
            if m < d0_blocks:
                self.assertTrue(np.all(out == 0), f"uplink block {m} should be silence before the UE's time 0")
            else:
                self.assertEqual(out[0].real, m - d0_blocks + 1, f"UE uplink block {m - d0_blocks} must land at gNB block {m}")

    def test_uplink_already_past_ue_time_zero_drops_the_late_part(self):
        gnb_tx = FakeRep(self.ctx, counter())
        counter_ul = FakeRep(self.ctx, counter())
        self.fakes += [gnb_tx, counter_ul]
        ue = UEPort("tcp://127.0.0.1:*", counter_ul.endpoint)
        self.broker = Broker(gnb_tx.endpoint, LO, [ue], block_samples=N, log=lambda m: None).start()
        self.gnb_rx = Puller(self.ctx, self.broker.gnb_rx_endpoint)
        ue_rx = Puller(self.ctx, ue.rx_endpoint)
        time.sleep(0.2)
        ue_rx.block()
        self.broker.ul_total = ue.d0 + 3 * N  # the gNB uplink is 3 blocks past the UE's time 0 (gNB rx ahead of tx)
        out = self.gnb_rx.block()
        self.assertEqual(out[0].real, 4)  # UE uplink block 3 (value 4) lands here; blocks 0..2 were in the past

    def test_stuck_ue_does_not_stall_the_downlink(self):
        self.make(idle_s=5.0)
        self.ue_rx[0].block()  # ue0 joins, then never pulls again
        before = self.broker.stats["dl_blocks"]
        time.sleep(1.0)
        self.assertGreater(self.broker.stats["dl_blocks"] - before, 50)
        self.assertGreater(self.broker.stats["dl_dropped"], 0)

    def test_downlink_fan_out_with_pathloss(self):
        self.make(pathloss=(0.0, 20.0))
        for _ in range(5):
            a, b = self.ue_rx[0].block(), self.ue_rx[1].block()
            self.assertEqual(len(a), N)
            self.assertTrue(np.all(a == a[0]))  # one gNB block, intact
            self.assertGreater(a[0].real, 0)
            self.assertTrue(np.allclose(b, b[0]))
            self.assertGreater(b[0].real, 0)
        # Same gNB stream reaches both UEs; UE1 is 20 dB (x0.1) lower than the gNB block it carries.
        a, b = self.ue_rx[0].block(), self.ue_rx[1].block()
        self.assertTrue(abs(a[0].real - round(a[0].real)) < 1e-6)
        self.assertAlmostEqual(b[0].real * 10, round(b[0].real * 10), places=4)

    def test_uplink_is_sum_with_pathloss(self):
        self.make(pathloss=(0.0, 6.0206))  # ue1 at half amplitude
        for u in self.ue_rx:  # a UE becomes active by asking for downlink
            u.block()
        out = self.ul_until(1j * 1 + 1j * 2 * 0.5)
        self.assertEqual(len(out), N)

    def test_uplink_only_counts_active_ues(self):
        self.make(ul_gen=(1j, 2j, 4j), pathloss=(0.0, 0.0, 0.0))
        self.ue_rx[0].block()
        self.ue_rx[2].block()  # ue1 never joins
        self.ul_until(5j)

    def test_ue_leaving_drops_out_of_the_sum(self):
        self.make(idle_s=0.4)
        self.ue_rx[0].block()
        self.ue_rx[1].block()
        self.ul_until(3j)
        deadline = time.time() + 5
        while time.time() < deadline:  # only ue0 keeps asking for downlink
            self.ue_rx[0].block()
            if np.allclose(self.gnb_rx.block(), 1j):
                return
        self.fail("ue1 stayed in the uplink sum after it went idle")

    def test_ue_rejoin_gets_fresh_downlink(self):
        self.make(idle_s=0.3)
        for _ in range(3):
            self.ue_rx[0].block()
        time.sleep(0.8)  # ue0 goes idle, gNB keeps running
        self.assertGreater(self.broker.stats["dl_blocks"], 3)
        self.assertGreater(self.ue_rx[0].block()[0].real, 3)

    def test_uplink_silence_when_ue_tx_is_dead(self):
        self.make(ul_wait_s=0.2)
        self.ue_rx[0].block()
        self.ue_rx[1].block()
        self.fakes[1].stop = True  # ue0's tx stops answering, ue1 still answers
        out = None
        deadline = time.time() + 5
        while time.time() < deadline:
            self.ue_rx[1].block()
            out = self.gnb_rx.block()
            if np.allclose(out, 2j):
                break
        self.assertTrue(np.allclose(out, 2j))
        self.assertGreater(self.broker.stats["ul_missing"], 0)

    def test_cli_rejects_bad_pathloss_list(self):
        with self.assertRaises(SystemExit):
            main(["--ues", "3", "--pathloss-db", "1,2"])


def free_port():
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class BackendWiringTest(unittest.TestCase):
    def test_process_backend_starts_broker_and_fills_ports(self):
        import tempfile
        d = tempfile.mkdtemp()
        rx, tx, gnb_rx = free_port(), free_port(), free_port()
        sc = {"work": {"dir": d}, "broker": {"ues": 2, "ue_rx_base": rx, "ue_tx_base": tx, "pathloss_db": [0, 3],
                                            "gnb_tx": "tcp://127.0.0.1:1", "gnb_rx": f"tcp://127.0.0.1:{gnb_rx}"},
              "ue": {"cmd": ["srsue", "{conf}", "--rf.device_args=tx_port=tcp://*:{ue_tx_port},rx_port=tcp://localhost:{ue_rx_port}"],
                     "conf_template": os.path.join(d, "t")}}
        open(sc["ue"]["conf_template"], "w").write("rx={ue_rx_port} tx={ue_tx_port}")
        be = ProcessBackend(sc)
        self.assertIn(f"tx_port=tcp://*:{tx + 1},rx_port=tcp://localhost:{rx + 1}", be._fmt(sc["ue"]["cmd"], 1)[-1])
        cmd = be._broker_cmd()
        self.assertEqual(cmd[cmd.index("--pathloss-db") + 1], "0,3")
        be.start_stack()
        try:
            ctx = zmq.Context()
            s = ctx.socket(zmq.REQ)
            s.setsockopt(zmq.LINGER, 0)
            s.connect(f"tcp://127.0.0.1:{rx}")
            s.send(b"\0")
            self.assertEqual(len(s.recv()), 1920 * 8)  # no gNB behind it: silence, so the UE clock still runs
            ctx.destroy(linger=0)
        finally:
            be.stop_stack()


if __name__ == "__main__":
    unittest.main()
