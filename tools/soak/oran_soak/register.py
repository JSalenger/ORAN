"""Failure register: collects crashes, asserts, attach failures and throughput drops.

The JSON output is a superset of `oran-homelab trace --json` (keys: complete, furthest_stage, stopped_before, hint,
stages, signatures, possible_spec_gaps, recent_errors) so the same consumers can read both. Soak-specific data lives
under `failures` and `soak`.
"""

import json
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "homelab"))
from oran_homelab import trace as tr  # noqa: E402

ASSERT_RX = re.compile(r"(?i)\bassert(ion)?\b.*(fail|violat)|\bAssertion\b|\bFatal\b|terminate called|SIGSEGV|Segmentation fault|"
                       r"AddressSanitizer|UndefinedBehaviorSanitizer|backward-cpp|Stack trace")


# Runtime-health signatures (kind, regex, short label). Detail is the label so repeats collapse into one entry with a count.
HEALTH = [
    ("realtime_failure", re.compile(r"Real-time failure in RU: received late DL"), "RU: late DL request (slot deadline missed)"),
    ("realtime_failure", re.compile(r"Real-time failure in RU: detected late PRACH"), "RU: late PRACH request"),
    ("harq_anomaly", re.compile(r"Discarding CRC. Cause: UL HARQ process is not expecting CRC"), "SCHED: UL HARQ not expecting CRC"),
    ("overload", re.compile(r"\bdiscarded\b.*(queue|full)|queue is full|pool.*(deplet|exhaust)", re.I), "queue/pool overload"),
]


@dataclass
class Failure:
    kind: str          # crash | assert | attach_failure | detach_failure | throughput_drop | stall
    component: str     # gnb | core | ue<N> | traffic | harness
    t_s: float         # seconds since soak start
    detail: str
    ue: int | None = None
    count: int = 1


@dataclass
class Register:
    failures: list = field(default_factory=list)
    attach_attempts: int = 0
    attach_ok: int = 0
    detach_attempts: int = 0
    detach_ok: int = 0
    mbps_samples: list = field(default_factory=list)  # (t_s, mbps)
    duration_s: float = 0.0
    seed: int | None = None
    ue_count: int = 0

    def add(self, kind, component, t_s, detail, ue=None):
        # Collapse repeats of the same (kind, component, detail) into a count.
        for f in self.failures:
            if (f.kind, f.component, f.detail, f.ue) == (kind, component, detail, ue):
                f.count += 1
                return f
        f = Failure(kind, component, round(t_s, 2), detail[:300], ue)
        self.failures.append(f)
        return f

    def scan_log(self, component, lines, t_s):
        for ln in lines:
            if ASSERT_RX.search(ln):
                self.add("assert", component, t_s, ln.strip())
            if "[W]" in ln or "[E]" in ln:
                # Generic warning/error: strip numbers so repeats of one message collapse into one counted entry.
                body = re.sub(r"^\S+\s+", "", ln.strip())
                body = re.sub(r"\[\s*[\d.]+\]|0x[0-9a-fA-F]+|\d+(\.\d+)?", "#", body)
                self.add("log_warning" if "[W]" in ln else "log_error", component, t_s, body)
            for kind, rx, label in HEALTH:
                if rx.search(ln):
                    self.add(kind, component, t_s, label)

    def to_dict(self, log_lines: list[str]) -> dict:
        rep = tr.analyse(log_lines)
        d = json.loads(tr.to_json(rep))
        d["kind"] = "soak"
        d["generated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        d["failures"] = [f.__dict__ for f in self.failures]
        mb = [m for _, m in self.mbps_samples]
        d["soak"] = {
            "duration_s": round(self.duration_s, 1), "seed": self.seed, "ues": self.ue_count,
            "attach_attempts": self.attach_attempts, "attach_ok": self.attach_ok,
            "attach_success_rate": round(self.attach_ok / self.attach_attempts, 4) if self.attach_attempts else None,
            "detach_attempts": self.detach_attempts, "detach_ok": self.detach_ok,
            "mbps_min": min(mb) if mb else None, "mbps_median": sorted(mb)[len(mb) // 2] if mb else None,
            "mbps_max": max(mb) if mb else None,
        }
        return d

    def summary(self, d: dict) -> str:
        s = d["soak"]
        out = [f"Soak {s['duration_s']}s, {s['ues']} UEs: attach {s['attach_ok']}/{s['attach_attempts']}, "
               f"detach {s['detach_ok']}/{s['detach_attempts']}, Mbit/s min/med/max "
               f"{s['mbps_min']}/{s['mbps_median']}/{s['mbps_max']}"]
        if not self.failures:
            out.append("No failures recorded.")
        for f in sorted(self.failures, key=lambda f: f.t_s):
            out.append(f"  t={f.t_s:>7}s {f.kind:<16} {f.component:<8} x{f.count}  {f.detail[:110]}")
        return "\n".join(out)
