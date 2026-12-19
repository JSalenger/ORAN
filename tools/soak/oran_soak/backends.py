"""Backends: `process` drives a real gNB/core/UE processes, `mock` simulates a flaky RAN to test the harness itself."""

import os
import random
import re
import signal
import subprocess
import time


class Backend:
    def start_stack(self) -> None: ...
    def stop_stack(self) -> None: ...
    def ue_attach(self, ue: int) -> tuple[bool, str]: ...
    def ue_detach(self, ue: int) -> tuple[bool, str]: ...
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
    def __init__(self, path):
        self.path, self.pos, self.all = path, 0, []

    def new(self) -> list[str]:
        try:
            with open(self.path, errors="replace") as f:
                f.seek(self.pos)
                data = f.read()
                self.pos = f.tell()
        except FileNotFoundError:
            return []
        lines = data.splitlines()
        self.all += lines
        return lines


class ProcessBackend(Backend):
    """Scenario keys (TOML):
      [work] dir = "/tmp/oran-soak"
      [[stack]]  name = "gnb"|"core"..., cmd = [...], ready = "regex in log" (optional), ready_timeout_s = 60
      [ue]  cmd = [...]  with {ue} {imsi} {logfile} {conf} placeholders; attach_ok = regex; attach_timeout_s;
            detach_signal = "SIGINT"; detach_timeout_s; confs optional per-UE config template path `conf_template`
      [traffic] cmd = [...] with {ue}; mbps_regex = "([0-9.]+) Mbits/sec"
    """

    def __init__(self, sc: dict):
        self.sc, self.dir = sc, sc.get("work", {}).get("dir", "/tmp/oran-soak")
        os.makedirs(self.dir, exist_ok=True)
        self.stack, self.ues, self.tails, self.reported = {}, {}, {}, set()

    def _spawn(self, name, cmd, log):
        f = open(log, "w")
        p = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT, start_new_session=True)
        self.tails.setdefault(name, Tail(log))
        return p

    def start_stack(self):
        for s in self.sc.get("stack", []):
            log = os.path.join(self.dir, f"{s['name']}.log")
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
                         conf=os.path.join(self.dir, f"ue{ue}.conf"), ue_ip=f"10.45.0.{ue + 2}") for c in cmd]

    def ue_attach(self, ue):
        c = self.sc["ue"]
        if tpl := c.get("conf_template"):
            with open(tpl) as f, open(os.path.join(self.dir, f"ue{ue}.conf"), "w") as o:
                o.write(f.read().format(ue=ue, imsi=c.get("imsi_base", 1010123456000) + ue))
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
        return False, f"ue{ue} attach timeout after {c.get('attach_timeout_s', 30)}s"

    def ue_detach(self, ue):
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
        self.up, self.n_attach, self.crashed, self.sent_crash, self.lines = set(), 0, False, False, []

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
