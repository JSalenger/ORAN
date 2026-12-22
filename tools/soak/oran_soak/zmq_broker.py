"""ZMQ broker so one gNB can talk to several srsUEs over the srsRAN/OCUDU ZMQ radio.

The ZMQ radio is point to point: each side has a REP socket that serves its samples (cf32, interleaved I/Q) and a REQ socket
that pulls the peer's samples. With N UEs something has to copy the gNB downlink to every UE and add the UE uplinks
together. This broker does that, with an optional per-UE gain / path loss, so it replaces the usual GNU Radio flowgraph.

    gNB tx (REP)  <--REQ--  broker  --REP-->  UE i rx (REQ)        downlink: copied to every active UE
    gNB rx (REQ)  --REQ-->  broker  <--REP--  UE i tx (REP)        uplink: summed over every active UE

Point the gNB at the broker (`tx_port=tcp://*:2000`, `rx_port=tcp://localhost:2001`) and give UE i `rx_port=tcp://localhost:<ue_rx_base+i>`
and `tx_port=tcp://*:<ue_tx_base+i>`. A UE is "active" while it keeps requesting downlink samples, so UEs can start, stop and
restart (attach/detach churn) without restarting the broker. An inactive UE contributes nothing to the uplink.
Blocks are forwarded as the gNB sent them; the uplink block size is `--block-samples`, or the downlink block size if unset.

Not validated against a real gNB + srsUE pair yet (see README); the protocol handling is tested with fake peers.
"""

import argparse
import queue
import sys
import threading
import time
from dataclasses import dataclass, field

import numpy as np
import zmq

SAMPLE_BYTES = 8  # complex64


def db_to_amp(db: float) -> float:
    return 10.0 ** (db / 20.0)


@dataclass
class UEPort:
    rx_bind: str  # broker REP the UE's rx connects to (downlink)
    tx_connect: str  # UE's tx REP the broker pulls uplink from
    dl_pathloss_db: float = 0.0
    ul_pathloss_db: float = 0.0
    # runtime state
    last_req: float = 0.0
    dl_q: "queue.Queue[tuple[int, bytes]]" = field(default_factory=lambda: queue.Queue(maxsize=8))
    ul_q: "queue.Queue[np.ndarray]" = field(default_factory=lambda: queue.Queue(maxsize=8))
    ul_left: np.ndarray = field(default_factory=lambda: np.zeros(0, np.complex64))
    rx_endpoint: str = ""
    was_active: bool = False
    d0: int | None = None  # gNB sample position of the UE's first downlink sample: UE time t is gNB time d0 + t, both ways
    aligned: bool = False  # the uplink skip for this join has been worked out
    skip: int = 0  # UE uplink samples that are already in the gNB's past and must be dropped
    reset_tx: bool = False  # set when the UE (re)joins: drop its old uplink stream


def _scale(buf: bytes, db: float) -> bytes:
    if db == 0.0:
        return buf
    n = len(buf) // SAMPLE_BYTES * SAMPLE_BYTES
    return (np.frombuffer(buf[:n], np.complex64) * np.float32(db_to_amp(-db))).tobytes()


class Broker:
    def __init__(self, gnb_tx: str, gnb_rx_bind: str, ues: list[UEPort], block_samples: int | None = None,
                 sample_rate: float | None = None, realtime: bool = False, idle_s: float = 2.0, ul_wait_s: float = 0.5,
                 log=print):
        self.gnb_tx, self.gnb_rx_bind, self.ues = gnb_tx, gnb_rx_bind, ues
        self.block_samples = block_samples or (int(sample_rate // 1000) if sample_rate else None)
        self.period = (self.block_samples / sample_rate) if (realtime and sample_rate and self.block_samples) else 0.0
        self.idle_s, self.ul_wait_s, self.log = idle_s, ul_wait_s, log
        self.ctx = zmq.Context()
        self.stop_ev = threading.Event()
        self.threads: list[threading.Thread] = []
        self.gnb_rx_endpoint = ""
        self.dl_block_samples = 0
        self.dl_total = 0  # samples of gNB downlink pulled so far
        self.ul_total = 0  # samples of uplink served to the gNB so far
        self.stats = {"dl_blocks": 0, "ul_blocks": 0, "dl_dropped": 0, "ul_missing": 0, "ul_dropped": 0, "timeouts": 0}

    # -- plumbing ---------------------------------------------------------------------------------------------------
    def _rep(self, ep: str):
        s = self.ctx.socket(zmq.REP)
        s.setsockopt(zmq.LINGER, 0)
        s.bind(ep)
        return s, s.getsockopt(zmq.LAST_ENDPOINT).decode()

    def _req(self, ep: str):
        s = self.ctx.socket(zmq.REQ)
        s.setsockopt(zmq.LINGER, 0)
        s.connect(ep)
        return s

    def _active(self, ue: UEPort, now: float | None = None) -> bool:
        return (now or time.monotonic()) - ue.last_req < self.idle_s

    def _track(self, i: int, ue: UEPort):
        a = self._active(ue)
        if a != ue.was_active:
            ue.was_active = a
            self.log(f"broker: ue{i} {'active' if a else 'inactive'}")

    def start(self) -> "Broker":
        self._gnb_rx, self.gnb_rx_endpoint = self._rep(self.gnb_rx_bind)
        self._ue_rx = []
        for ue in self.ues:
            s, ue.rx_endpoint = self._rep(ue.rx_bind)
            self._ue_rx.append(s)
        jobs = [self._downlink, self._uplink] + [lambda i=i: self._ue_rx_loop(i) for i in range(len(self.ues))] \
            + [lambda i=i: self._ue_tx_loop(i) for i in range(len(self.ues))]
        for j in jobs:
            t = threading.Thread(target=j, daemon=True)
            t.start()
            self.threads.append(t)
        return self

    def stop(self):
        self.stop_ev.set()
        for t in self.threads:
            t.join(3)
        for s in [self._gnb_rx, *self._ue_rx]:
            s.close(linger=0)
        self.ctx.term()

    def _recv(self, sock, timeout_ms: int):
        """Next message, or None on timeout / shutdown."""
        while not self.stop_ev.is_set():
            if sock.poll(min(timeout_ms, 200)):
                return sock.recv()
            timeout_ms -= 200
            if timeout_ms <= 0:
                return None
        return None

    # -- downlink: gNB -> every active UE ---------------------------------------------------------------------------
    def _downlink(self):
        req = self._req(self.gnb_tx)
        while not self.stop_ev.is_set():
            req.send(b"\0")
            buf = self._recv(req, 1000)
            if buf is None:
                if self.stop_ev.is_set():
                    break
                self.stats["timeouts"] += 1
                req.close()
                req = self._req(self.gnb_tx)  # a REQ socket that missed its reply is stuck; start over
                continue
            self.dl_block_samples = len(buf) // SAMPLE_BYTES
            start, self.dl_total = self.dl_total, self.dl_total + self.dl_block_samples
            self.stats["dl_blocks"] += 1
            now = time.monotonic()
            for ue in self.ues:
                if not self._active(ue, now):
                    continue
                item = (start, _scale(buf, ue.dl_pathloss_db))
                while True:
                    try:
                        ue.dl_q.put_nowait(item)
                        break
                    except queue.Full:
                        # A UE that stopped pulling (killed, or stuck) must not stall the gNB: its tx ring would fill and the
                        # whole radio would run into overflow. Drop that UE's oldest block instead.
                        self.stats["dl_dropped"] += 1
                        try:
                            ue.dl_q.get_nowait()
                        except queue.Empty:
                            pass
        req.close()

    def _ue_rx_loop(self, i: int):
        ue, sock = self.ues[i], self._ue_rx[i]
        while not self.stop_ev.is_set():
            if self._recv(sock, 200) is None:
                self._track(i, ue)
                continue
            if not self._active(ue):  # (re)joining: start from fresh samples, not a backlog
                while not ue.dl_q.empty():
                    ue.dl_q.get_nowait()
                ue.d0 = None
                ue.aligned = False
                ue.reset_tx = True
            ue.last_req = time.monotonic()
            self._track(i, ue)
            try:
                start, buf = ue.dl_q.get(timeout=self.idle_s)
            except queue.Empty:  # nothing to send: reply with silence so the UE's clock keeps running
                start, buf = self.dl_total, bytes((self.dl_block_samples or self.block_samples or 1920) * SAMPLE_BYTES)
            if ue.d0 is None:
                ue.d0 = start
                self.log(f"broker: ue{i} time 0 = gNB sample {start} (downlink at {self.dl_total}, uplink at {self.ul_total}, "
                         f"lead {(self.dl_total - self.ul_total) / max(self.dl_block_samples, 1):.1f} blocks)")
            sock.send(buf)

    # -- uplink: every active UE -> summed -> gNB -------------------------------------------------------------------
    def _ue_tx_loop(self, i: int):
        ue = self.ues[i]
        req = None
        while not self.stop_ev.is_set():
            if not self._active(ue):
                self._track(i, ue)
                time.sleep(0.02)
                continue
            if ue.reset_tx:  # the UE (re)joined: start a fresh uplink stream
                ue.reset_tx = False
                if req:
                    req.close()
                req = None
                while not ue.ul_q.empty():
                    ue.ul_q.get_nowait()
                ue.ul_left = ue.ul_left[:0]
            if req is None:
                req = self._req(ue.tx_connect)
            req.send(b"\0")
            buf = self._recv(req, 1000)
            if buf is None:
                req.close()
                req = None
                continue
            a = np.frombuffer(buf[:len(buf) // SAMPLE_BYTES * SAMPLE_BYTES], np.complex64) * np.float32(db_to_amp(-ue.ul_pathloss_db))
            try:
                ue.ul_q.put(a, timeout=self.idle_s)
            except queue.Full:
                self.stats["ul_dropped"] += 1
        if req:
            req.close()

    def _ul_block_size(self) -> int:
        return self.block_samples or self.dl_block_samples or 1920

    def _take(self, ue: UEPort, n: int) -> np.ndarray | None:
        """Exactly n samples from this UE's uplink stream, or None if it could not deliver them in time."""
        deadline = time.monotonic() + self.ul_wait_s
        while len(ue.ul_left) < n:
            try:
                ue.ul_left = np.concatenate([ue.ul_left, ue.ul_q.get(timeout=max(deadline - time.monotonic(), 0.001))])
            except queue.Empty:
                return None
        out, ue.ul_left = ue.ul_left[:n], ue.ul_left[n:]
        return out

    def _uplink(self):
        last = 0.0
        while not self.stop_ev.is_set():
            if self._recv(self._gnb_rx, 200) is None:
                continue
            if self.period:
                time.sleep(max(0.0, last + self.period - time.monotonic()))
                last = time.monotonic()
            n = self._ul_block_size()
            acc = np.zeros(n, np.complex64)
            now = time.monotonic()
            for ue in self.ues:
                if not self._active(ue, now):
                    ue.ul_left = ue.ul_left[:0]
                    continue
                if ue.d0 is None:
                    continue
                # UE time 0 is gNB time d0, so the UE's first uplink sample goes to gNB uplink position d0. Without this the
                # uplink would be shifted by however many blocks the UE joined late, and a shift of even 1 ms puts the PRACH
                # preamble outside the gNB's detection window.
                if not ue.aligned:
                    ue.aligned = True
                    ue.skip = max(self.ul_total - ue.d0, 0)  # the gNB uplink is already past the UE's time 0: drop that part
                while ue.skip > 0:
                    k = min(ue.skip, n)
                    if self._take(ue, k) is None:
                        break
                    ue.skip -= k
                if ue.skip > 0:
                    continue
                pre = min(max(ue.d0 - self.ul_total, 0), n)
                if pre == n:
                    continue
                blk = self._take(ue, n - pre)
                if blk is None:
                    self.stats["ul_missing"] += 1
                else:
                    acc[pre:] += blk
            self.ul_total += n
            self.stats["ul_blocks"] += 1
            self._gnb_rx.send(acc.tobytes())


def _list(s: str, n: int, name: str) -> list[float]:
    v = [float(x) for x in s.split(",")]
    if len(v) == 1:
        v *= n
    if len(v) != n:
        raise SystemExit(f"--{name}: give 1 value or one per UE ({n})")
    return v


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="oran-zmq-broker", description=__doc__.split("\n\n")[0])
    p.add_argument("--ues", type=int, required=True)
    p.add_argument("--gnb-tx", default="tcp://127.0.0.1:2000", help="gNB tx_port (broker connects to it)")
    p.add_argument("--gnb-rx", default="tcp://*:2001", help="where the gNB's rx_port connects (broker binds)")
    p.add_argument("--ue-rx-base", type=int, default=2100, help="UE i rx_port = tcp://localhost:BASE+i (broker binds)")
    p.add_argument("--ue-tx-base", type=int, default=2200, help="UE i tx_port = tcp://*:BASE+i (broker connects)")
    p.add_argument("--ue-host", default="127.0.0.1")
    p.add_argument("--pathloss-db", default="0", help="both directions; 1 value or comma list per UE")
    p.add_argument("--dl-pathloss-db", help="override downlink only")
    p.add_argument("--ul-pathloss-db", help="override uplink only")
    p.add_argument("--sample-rate", type=float, help="Hz, used for --realtime and to default --block-samples to 1 ms")
    p.add_argument("--block-samples", type=int)
    p.add_argument("--realtime", action="store_true", help="pace uplink replies to the sample rate")
    p.add_argument("--stats-every", type=float, default=0, help="print counters every N seconds")
    a = p.parse_args(argv)
    both = _list(a.pathloss_db, a.ues, "pathloss-db")
    dl = _list(a.dl_pathloss_db, a.ues, "dl-pathloss-db") if a.dl_pathloss_db else both
    ul = _list(a.ul_pathloss_db, a.ues, "ul-pathloss-db") if a.ul_pathloss_db else both
    ues = [UEPort(f"tcp://*:{a.ue_rx_base + i}", f"tcp://{a.ue_host}:{a.ue_tx_base + i}", dl[i], ul[i]) for i in range(a.ues)]
    b = Broker(a.gnb_tx, a.gnb_rx, ues, a.block_samples, a.sample_rate, a.realtime, log=lambda m: print(m, flush=True)).start()
    print(f"broker: up, {a.ues} UE slot(s), gnb rx on {b.gnb_rx_endpoint}", flush=True)
    try:
        while True:
            time.sleep(a.stats_every or 3600)
            if a.stats_every:
                print(f"broker: stats {b.stats}", flush=True)
    except KeyboardInterrupt:
        pass
    b.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
