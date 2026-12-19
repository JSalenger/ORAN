"""Backends: `process` drives a real gNB/core/UE processes, `mock` simulates a flaky RAN to test the harness itself."""

import os
import random
import re
import signal
import subprocess
import sys
import time
from typing import Any


class Backend:
    def start_stack(self) -> None: ...
    def stop_stack(self) -> None: ...
    def ue_attach(self, ue: int) -> tuple[bool, str]:
        raise NotImplementedError

    def ue_detach(self, ue: int) -> tuple[bool, str]:
        raise NotImplementedError

    passive = False

    def observe(self, now_wall: float) -> tuple[list[str], list[tuple[str, int, str]]]:
        """Passive backends return (new_lines, events); active ones have nothing to observe."""
        return [], []

    def measure_mbps(self) -> float | None: ...
    def poll(self) -> list[tuple[str, str, str]]:
        """Return new (component, kind, detail) problems, e.g. a process that died."""
        return []
    def log_lines(self) -> dict[str, list[str]]:
        """component -> new log lines since last call."""
        return {}
    def all_log_lines(self) -> list[str]:
        return []


class Tail:
    MAX_KEPT = 300_000  # a warning storm (millions of lines) must not fill memory; the head is what the tracer needs

    def __init__(self, path):
        self.path, self.pos, self.all, self.partial = path, 0, [], ""

    def new(self) -> list[str]:
        try:
            with open(self.path, errors="replace") as f:
                f.seek(self.pos)
                data = f.read()
                self.pos = f.tell()
        except FileNotFoundError:
            return []
        data = self.partial + data
        lines = data.split("\n")
        self.partial = lines.pop()  # a half-written last line is held back until its newline arrives
        if len(self.all) < self.MAX_KEPT:
            self.all += lines[:self.MAX_KEPT - len(self.all)]
        return lines


class ProcessBackend(Backend):
    """Scenario keys (TOML):
      [work] dir = "/tmp/oran-soak"
      [[stack]]  name = "gnb"|"core"..., cmd = [...], ready = "regex in log" (optional), ready_timeout_s = 60
      [ue]  cmd = [...]  with {ue} {imsi} {logfile} {conf} placeholders; attach_ok = regex; attach_timeout_s;
            detach_signal = "SIGINT"; detach_timeout_s; confs optional per-UE config template path `conf_template`
      [traffic] cmd = [...] with {ue}; mbps_regex = "([0-9.]+) Mbits/sec"
      [broker] (optional) starts oran_soak/zmq_broker.py before the stack so several srsUEs share one gNB over ZMQ:
            ues (number of UE slots), gnb_tx, gnb_rx, ue_rx_base, ue_tx_base, pathloss_db (number or list),
            sample_rate, block_samples, realtime; UE configs/cmds get {ue_rx_port} and {ue_tx_port} (broker defaults 2100+ue / 2200+ue)
    """

    def __init__(self, sc: dict):
        self.sc, self.dir = sc, sc.get("work", {}).get("dir", "/tmp/oran-soak")
        os.makedirs(self.dir, exist_ok=True)
        self.stack: dict[str, Any] = {}
        self.ues: dict[Any, Any] = {}
        self.tails: dict[str, Any] = {}
        self.reported: set[Any] = set()
        self.failed_attach: set[int] = set()
        self._rx_base = sc.get("broker", {}).get("ue_rx_base", 2100)
        self._tx_base = sc.get("broker", {}).get("ue_tx_base", 2200)

    def _spawn(self, name, cmd, log):
        f = open(log, "w")
        p = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
        self.tails.setdefault(name, Tail(log))
        return p

    def _broker_cmd(self) -> list[str]:
        b = self.sc["broker"]
        cmd = [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "zmq_broker.py"), "--ues", str(b["ues"]),
               "--ue-rx-base", str(self._rx_base), "--ue-tx-base", str(self._tx_base)]
        pl = b.get("pathloss_db", 0)
        cmd += ["--pathloss-db", ",".join(str(x) for x in pl) if isinstance(pl, list) else str(pl)]
        for key, flag in (("gnb_tx", "--gnb-tx"), ("gnb_rx", "--gnb-rx"), ("sample_rate", "--sample-rate"), ("block_samples", "--block-samples"), ("stats_every", "--stats-every")):
            if key in b:
                cmd += [flag, str(b[key])]
        if b.get("realtime"):
            cmd.append("--realtime")
        return cmd

    def start_stack(self):
        stack = list(self.sc.get("stack", []))
        if "broker" in self.sc:
            entry = {"name": "broker", "cmd": self._broker_cmd(), "ready": "broker: up", "ready_timeout_s": 20}
            if self.sc["broker"].get("after_stack"):  # start the broker once the gNB is up (the gNB then finds it waiting)
                stack.append(entry)
            else:
                stack.insert(0, entry)
        for s in stack:
            log = os.path.join(self.dir, f"{s['name']}.log")
            if s.get("external"):  # started and checked by the caller: only read its log
                self.tails.setdefault(s["name"], Tail(s.get("log", log)))
                continue
            p = self._spawn(s["name"], s["cmd"], log)
            self.stack[s["name"]] = p
            if s.get("ready"):
                end, rx = time.time() + s.get("ready_timeout_s", 60), re.compile(s["ready"])
                while time.time() < end and p.poll() is None:
                    if any(rx.search(l) for l in self.tails[s["name"]].new()):
                        break
                    time.sleep(0.5)
                else:
                    raise RuntimeError(f"{s['name']} not ready (exit={p.poll()}); see {log}")

    def stop_stack(self):
        for ue in list(self.ues):
            self.ue_detach(ue)
        for p in reversed(list(self.stack.values())):
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGINT)
        for p in self.stack.values():
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)

    def _fmt(self, cmd, ue):
        ue_c = self.sc["ue"]
        return [c.format(ue=ue, imsi=ue_c.get("imsi_base", 1010123456000) + ue, logfile=os.path.join(self.dir, f"ue{ue}.log"),
                         conf=os.path.join(self.dir, f"ue{ue}.conf"), ue_ip=f"10.45.0.{ue + 2}",
                         ue_rx_port=self._rx_base + ue, ue_tx_port=self._tx_base + ue) for c in cmd]

    def ue_attach(self, ue):
        c = self.sc["ue"]
        if tpl := c.get("conf_template"):
            with open(tpl) as f, open(os.path.join(self.dir, f"ue{ue}.conf"), "w") as o:
                o.write(f.read().format(ue=ue, imsi=c.get("imsi_base", 1010123456000) + ue,
                                        ue_rx_port=self._rx_base + ue, ue_tx_port=self._tx_base + ue))
        log = os.path.join(self.dir, f"ue{ue}.log")
        p = self._spawn(f"ue{ue}", self._fmt(c["cmd"], ue), log)
        self.ues[ue] = p
        rx, end = re.compile(c["attach_ok"]), time.time() + c.get("attach_timeout_s", 30)
        while time.time() < end:
            if p.poll() is not None:
                return False, f"ue{ue} exited with {p.returncode} before attach"
            if any(rx.search(l) for l in self.tails[f"ue{ue}"].new()):
                return True, "attached"
            time.sleep(0.5)
        # Stop the UE: left running it keeps sending PRACH and collides with the next UE that tries to attach.
        os.killpg(p.pid, signal.SIGKILL)
        p.wait(5)
        self.ues.pop(ue, None)
        self.failed_attach.add(ue)
        return False, f"ue{ue} attach timeout after {c.get('attach_timeout_s', 30)}s"

    def ue_detach(self, ue):
        if ue in self.failed_attach:  # the failed attach was already reported and the process stopped
            self.failed_attach.discard(ue)
            return True, "not attached (attach had failed)"
        p = self.ues.pop(ue, None)
        if p is None or p.poll() is not None:
            return False, f"ue{ue} not running at detach"
        os.killpg(p.pid, getattr(signal, self.sc["ue"].get("detach_signal", "SIGINT")))
        try:
            p.wait(self.sc["ue"].get("detach_timeout_s", 10))
            return True, "detached"
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            return False, f"ue{ue} did not exit {self.sc['ue'].get('detach_timeout_s', 10)}s after detach"

    def measure_mbps(self):
        t = self.sc.get("traffic")
        if not t or not self.ues:
            return None
        ue = min(self.ues)
        try:
            out = subprocess.run(self._fmt(t["cmd"], ue), capture_output=True, text=True, timeout=t.get("timeout_s", 30)).stdout
        except subprocess.TimeoutExpired:
            return 0.0
        m = re.findall(t.get("mbps_regex", r"([0-9.]+) Mbits/sec"), out)
        return float(m[-1]) if m else 0.0

    def poll(self):
        out = []
        for name, p in {**self.stack, **{f"ue{u}": q for u, q in self.ues.items()}}.items():
            rc = p.poll()
            if rc is not None and name not in self.reported and not name.startswith("ue"):
                self.reported.add(name)
                sig = f"signal {signal.Signals(-rc).name}" if rc < 0 else f"exit code {rc}"
                out.append((name, "crash", f"{name} died with {sig}"))
        return out

    def log_lines(self):
        return {n: t.new() for n, t in self.tails.items()}

    def all_log_lines(self):
        return [l for n, t in self.tails.items() if not n.startswith("ue") for l in t.all]


class MockBackend(Backend):
    """Deterministic fake RAN with injectable faults, used for the harness self-test and CI."""

    def __init__(self, sc: dict):
        m = sc.get("mock", {})
        self.rng = random.Random(m.get("seed", 1))
        self.attach_fail = m.get("attach_fail_rate", 0.05)
        self.detach_fail = m.get("detach_fail_rate", 0.02)
        self.crash_after_attaches = m.get("crash_after_attaches")
        self.drop_after_ues = m.get("throughput_drop_above_ues", 6)
        self.up: set[int] = set()
        self.lines: list[str] = []
        self.n_attach, self.crashed, self.sent_crash = 0, False, False

    def start_stack(self): self.lines.append("NGSetupResponse")
    def stop_stack(self): pass

    def ue_attach(self, ue):
        self.n_attach += 1
        if self.crash_after_attaches and self.n_attach >= self.crash_after_attaches:
            self.crashed = True
            self.lines.append("Assertion `ue_ctx != nullptr' failed in du_ue_manager.cpp:123")
            return False, "gnb crashed"
        if self.rng.random() < self.attach_fail:
            self.lines.append(f"[E] ue{ue} Registration reject 9")
            return False, "registration rejected"
        self.up.add(ue)
        self.lines += ["rrcSetupRequest", "Tx rrcSetup", "rrcSetupComplete", "InitialUEMessage", "DownlinkNASTransport", "UplinkNASTransport",
                       "securityModeComplete", "InitialContextSetupRequest", "ueCapabilityInformation", "rrcReconfigurationComplete",
                       "InitialContextSetupResponse", "PDUSessionResourceSetupResponse"]
        return True, "attached"

    def ue_detach(self, ue):
        if ue not in self.up:
            return False, "not attached"
        self.up.discard(ue)
        return self.rng.random() >= self.detach_fail, "detached"

    def measure_mbps(self):
        if not self.up:
            return None
        base = 90.0 * (0.3 if len(self.up) > self.drop_after_ues else 1.0)
        return round(base * self.rng.uniform(0.9, 1.05), 1)

    def poll(self):
        if self.crashed and not self.sent_crash:
            self.sent_crash = True
            return [("gnb", "crash", "gnb died with signal SIGABRT")]
        return []

    def log_lines(self):
        out, self.lines = {"gnb": self.lines}, []
        self.all = getattr(self, "all", []) + out["gnb"]
        return out

    def all_log_lines(self): return getattr(self, "all", [])


_UNIT = {"": 1.0, "k": 1e3, "M": 1e6, "G": 1e9}


def _rate(tok: str) -> float:
    m = re.fullmatch(r"([0-9.]+)([kMG]?)", tok)
    return float(m.group(1)) * _UNIT[m.group(2)] if m else 0.0


# pci rnti | cqi ri mcs brate ok nok (%) dl_bs | pusch rsrp ri mcs brate ok nok (%) bsr ta phr
ROW = re.compile(r"^\s*(\d+)\s+([0-9a-f]{2,4})\s*\|\s*(\d+)\s+\S+\s+\d+\s+(\S+)\s+(\d+)\s+(\d+)\s+(\d+)%\s+\S+\s*\|"
                 r"\s*\S+\s+\S+\s+\d+\s+\d+\s+(\S+)\s+(\d+)\s+(\d+)\s+(\d+)%")


class TestModeBackend(Backend):
    """Hardware-free multi-UE stress using the gNB's own test mode (no_core + ru_dummy): the gNB cycles N UEs through
    create / traffic / release by itself. The harness watches the metrics table, so attach/detach churn is observed
    (an RNTI appearing / disappearing), not driven. Scenario keys: [gnb] cmd, [testmode] gone_after_s, nok_pct_alarm."""

    passive = True

    def __init__(self, sc: dict):
        self.sc, self.dir = sc, sc.get("work", {}).get("dir", "/tmp/oran-soak")
        os.makedirs(self.dir, exist_ok=True)
        self.proc: Any = None
        self.tail: Any = None
        self.last_seen: dict[Any, Any] = {}
        self.rate: dict[Any, Any] = {}
        self.nok: dict[Any, Any] = {}
        self.last_ok: dict[Any, Any] = {}
        self.hist: dict[Any, Any] = {}
        self.window_s = sc.get("testmode", {}).get("window_s", 10)
        self.logtail = Tail(sc.get("gnb", {}).get("logfile", ""))
        self.events: list[Any] = []
        self.reported = False
        self.seen_ever: set[Any] = set()
        self.gone_after = sc.get("testmode", {}).get("gone_after_s", 2.5)
        self.nok_alarm = sc.get("testmode", {}).get("nok_pct_alarm", 5)

    def start_stack(self):
        g = self.sc["gnb"]
        log = os.path.join(self.dir, "gnb.stdout")
        self.proc = subprocess.Popen(g["cmd"], stdout=open(log, "w"), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                     start_new_session=True)
        self.tail = Tail(log)
        end = time.time() + g.get("ready_timeout_s", 60)
        while time.time() < end and self.proc.poll() is None:
            if any("gNB started" in l for l in self.tail.new()):
                return
            time.sleep(0.3)
        raise RuntimeError(f"gnb not ready (exit={self.proc.poll()}); see {log}")

    def stop_stack(self):
        if self.proc and self.proc.poll() is None:
            os.killpg(self.proc.pid, signal.SIGINT)
            try:
                self.proc.wait(10)
            except subprocess.TimeoutExpired:
                os.killpg(self.proc.pid, signal.SIGKILL)

    def observe(self, now_wall: float):
        """Return (new_lines, events) where events are ('attach'|'detach', rnti, detail)."""
        lines = self.tail.new()
        ev = []
        self.extra = self.logtail.new() if self.logtail.path else []
        for l in lines:
            m = ROW.match(l)
            if not m:
                continue
            rnti = m.group(2)
            dl_ok_now = int(m.group(5))
            if rnti not in self.last_seen or now_wall - self.last_seen[rnti] > self.gone_after:
                ev.append(("attach", rnti, "ue appeared in metrics"))
                self.seen_ever.add(rnti)
            elif dl_ok_now < self.last_ok.get(rnti, 0):
                # Counters restarted: the gNB released and re-created this UE (RNTI is reused within the guard time).
                ev += [("detach", rnti, "ue released"), ("attach", rnti, "ue re-created")]
            self.last_ok[rnti] = dl_ok_now
            self.last_seen[rnti] = now_wall
            self.rate[rnti] = _rate(m.group(4))
            hist = self.hist.setdefault(rnti, [])
            hist.append((now_wall, self.rate[rnti]))
            while hist and now_wall - hist[0][0] > self.window_s:
                hist.pop(0)
            dl_ok, dl_nok, ul_ok, ul_nok = int(m.group(5)), int(m.group(6)), int(m.group(9)), int(m.group(10))
            tot = dl_ok + dl_nok + ul_ok + ul_nok
            if tot and 100.0 * (dl_nok + ul_nok) / tot > self.nok_alarm:
                ev.append(("nok", rnti, f"rnti {rnti} HARQ nok {100.0 * (dl_nok + ul_nok) / tot:.1f}% (dl {dl_nok}/{dl_ok + dl_nok}, ul {ul_nok}/{ul_ok + ul_nok})"))
        for rnti, t in list(self.last_seen.items()):
            if now_wall - t > self.gone_after and rnti in self.rate:
                self.rate.pop(rnti)
                ev.append(("detach", rnti, "ue left metrics"))
        return (self.extra if self.logtail.path else lines), ev

    def measure_mbps(self):
        # Only report with the full UE set up, otherwise attach/detach ramps look like throughput drops.
        self.peak = max(getattr(self, "peak", 0), len(self.rate))
        if not self.rate or len(self.rate) < self.peak:
            return None
        # Median per UE over the window: the gNB's own create/release cycle makes single metrics ticks dip by design.
        med = lambda h: sorted(r for _, r in h)[len(h) // 2]
        return round(sum(med(h) for h in self.hist.values() if h) / 1e6, 1)

    def poll(self):
        rc = self.proc.poll() if self.proc else None
        if rc is not None and not self.reported:
            self.reported = True
            sig = f"signal {signal.Signals(-rc).name}" if rc < 0 else f"exit code {rc}"
            return [("gnb", "crash", f"gnb died with {sig}")]
        return []

    def all_log_lines(self):
        return (self.tail.all if self.tail else []) + self.logtail.all
