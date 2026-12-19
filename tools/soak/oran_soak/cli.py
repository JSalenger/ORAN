"""oran-soak: multi-UE attach/detach churn + traffic soak, writes a failure register JSON."""

import argparse
import json
import tomllib

from .backends import MockBackend, ProcessBackend, TestModeBackend
from .meta import stamp
from .runner import run


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="oran-soak")
    p.add_argument("scenario", help="scenario TOML (see scenarios/)")
    p.add_argument("--ues", type=int, default=4)
    p.add_argument("--duration", type=float, default=120, help="seconds (of scenario time)")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--backend", choices=["process", "mock", "testmode"], help="override scenario backend")
    p.add_argument("--time-scale", type=float, default=1.0, help="mock only: run scenario time faster than real time")
    p.add_argument("--traffic-every", type=float, default=10)
    p.add_argument("--keep-going", action="store_true", help="do not stop at the first gNB/core crash")
    p.add_argument("--json", default="soak-register.json", help="where to write the failure register")
    a = p.parse_args(argv)
    with open(a.scenario, "rb") as f:
        sc = tomllib.load(f)
    kind = a.backend or sc.get("backend", "process")
    be = {"mock": MockBackend, "testmode": TestModeBackend}.get(kind, ProcessBackend)(sc)
    reg, lines = run(be, a.ues, a.duration, a.seed, a.traffic_every, a.time_scale if kind == "mock" else 1.0,
                     not a.keep_going, **sc.get("churn", {}))
    d = stamp(reg.to_dict(lines), "soak")
    with open(a.json, "w") as f:
        json.dump(d, f, indent=2)
    print(reg.summary(d))
    print(f"register written to {a.json}")
    return 1 if reg.failures else 0
