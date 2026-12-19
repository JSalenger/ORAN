"""Deterministic attach/detach churn schedule for N UEs."""

import random
from dataclasses import dataclass


@dataclass
class Event:
    t_s: float
    ue: int
    action: str  # attach | detach


def schedule(n_ues: int, duration_s: float, seed: int, min_up_s: float = 20, max_up_s: float = 90,
             min_down_s: float = 3, max_down_s: float = 20, ramp_s: float = 30) -> list[Event]:
    """Each UE attaches at a random point in the ramp, stays up a random time, detaches, waits, repeats."""
    rng = random.Random(seed)
    ev = []
    for ue in range(n_ues):
        t = rng.uniform(0, ramp_s)
        while t < duration_s:
            ev.append(Event(round(t, 2), ue, "attach"))
            t += rng.uniform(min_up_s, max_up_s)
            if t >= duration_s:
                break
            ev.append(Event(round(t, 2), ue, "detach"))
            t += rng.uniform(min_down_s, max_down_s)
    return sorted(ev, key=lambda e: (e.t_s, e.ue))
