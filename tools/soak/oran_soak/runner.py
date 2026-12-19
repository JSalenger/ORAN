import time

from .backends import Backend
from .churn import schedule
from .register import Register

DROP_FRACTION = 0.5   # a sample below this fraction of the running median is a throughput drop
MIN_SAMPLES = 3


def run(be: Backend, n_ues: int, duration_s: float, seed: int, traffic_every_s: float = 10, time_scale: float = 1.0,
        stop_on_crash: bool = True, log=print, **churn_kw) -> tuple[Register, list[str]]:
    reg = Register(seed=seed, ue_count=n_ues)
    ev = schedule(n_ues, duration_s, seed, **churn_kw)
    t0, i, next_traffic = time.time(), 0, traffic_every_s
    now = lambda: (time.time() - t0) * time_scale
    be.start_stack()
    try:
        while now() < duration_s:
            t = now()
            for comp, lines in be.log_lines().items():
                reg.scan_log(comp, lines, t)
            for comp, kind, detail in be.poll():
                reg.add(kind, comp, t, detail)
                log(f"[{t:7.1f}s] {kind}: {detail}")
                if kind == "crash" and stop_on_crash:
                    reg.duration_s = t
                    return reg, be.all_log_lines()
            if getattr(be, "passive", False):
                lines, obs = be.observe(time.time())
                reg.scan_log("gnb", lines, t)
                for kind, rnti, detail in obs:
                    if kind == "attach":
                        reg.attach_attempts += 1
                        reg.attach_ok += 1
                    elif kind == "detach":
                        reg.detach_attempts += 1
                        reg.detach_ok += 1
                    else:
                        reg.add("harq_errors", "gnb", t, detail, None)
            elif i < len(ev) and ev[i].t_s <= t:
                e = ev[i]
                i += 1
                if e.action == "attach":
                    reg.attach_attempts += 1
                    ok, why = be.ue_attach(e.ue)
                    reg.attach_ok += ok
                    if not ok:
                        reg.add("attach_failure", f"ue{e.ue}", t, why, e.ue)
                else:
                    reg.detach_attempts += 1
                    ok, why = be.ue_detach(e.ue)
                    reg.detach_ok += ok
                    if not ok:
                        reg.add("detach_failure", f"ue{e.ue}", t, why, e.ue)
                continue
            if t >= next_traffic:
                next_traffic += traffic_every_s
                m = be.measure_mbps()
                if m is not None:
                    prior = sorted(x for _, x in reg.mbps_samples)
                    if len(prior) >= MIN_SAMPLES and m < DROP_FRACTION * prior[len(prior) // 2]:
                        reg.add("throughput_drop", "traffic", t, f"{m} Mbit/s vs median {prior[len(prior) // 2]} Mbit/s")
                    reg.mbps_samples.append((t, m))
                continue
            time.sleep(0.05 / max(time_scale, 1))
    finally:
        reg.duration_s = min(now(), duration_s)
        be.stop_stack()
        for comp, lines in be.log_lines().items():
            reg.scan_log(comp, lines, reg.duration_s)
    return reg, be.all_log_lines()
