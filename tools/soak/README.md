# oran-soak

Multi-UE soak/stress harness. It drives attach/detach churn plus periodic traffic against a gNB + core, watches for
crashes, assertion failures, attach/detach failures and throughput drops, and writes a **failure register** JSON that is a
superset of `oran-homelab trace --json` (same `signatures`, `possible_spec_gaps`, `stages` keys, plus `failures` and `soak`).

    python -m oran_soak scenarios/mock.toml --ues 8 --duration 300 --time-scale 100   # harness self-test, no RAN needed
    python -m oran_soak scenarios/zmq-srsue.toml --ues 4 --duration 3600 --json register.json   # real run

Backends: `mock` (simulated flaky RAN, used by tests) and `process` (spawns the gNB/core from the scenario and one UE
process per simulated UE, success is a regex on the UE log, detach is a signal). The same seed gives the same churn schedule.

Status: the `process` backend is untested against a real OCUDU/Open5GS/srsUE stack so far. srsUE's ZMQ link is
point-to-point, so more than one UE needs a ZMQ broker between the gNB and the UEs (GNU Radio flowgraph).

Tests: `python -m unittest discover -s tools/soak/tests`
