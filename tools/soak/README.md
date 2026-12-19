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

## Hardware-free run that works today (`testmode` backend)
`scenarios/testmode.toml` starts an OCUDU gNB with `no_core` and `ru_dummy` and uses the gNB's own test mode to cycle 16
UEs through create / traffic / release, with no core or radio. Copy `scenarios/gnb-testmode.yml` to `/tmp/oran-soak/` and
point the `gnb` command at your build. It exercises DU/MAC/scheduler/RLC/F1/E1, not RRC/NAS or the PHY.

    python -m oran_soak scenarios/testmode.toml --duration 300 --traffic-every 5

First run (4-core sandbox, OCUDU `dev` d2d42df, 16 UEs, 300 s): no crash or assert. Findings: warning bursts at start-up
(late UL/DL requests, `Payload pool is empty` BSR discards, UCI/CRC discarded because no grant was found) and
single-tick throughput dips from about 95 to about 35 Mbit/s. The late-slot warnings are likely CPU starvation on
4 cores at real-time slot rate, so they need a rerun on a bigger machine before being called RAN bugs.

Triage of that first run: the throughput dips line up exactly with the gNB's own create/release cycle (one dip per
5 s cycle while the 16 test UEs are re-created), so they are a test-mode artefact. The backend now reports the median per
UE over a 10 s window so they no longer raise `throughput_drop`. `Payload pool is empty` (BSR) only appeared during bursts
of late slots: test mode injects a BSR per PUSCH CRC, and the scheduler thread stalled under CPU starvation, so the 128-entry
pool ran dry. No scheduler bug was found; rerun on a larger machine to confirm.

## Fuzzing
OCUDU already ships libFuzzer/AFL++ harnesses in `tests/fuzz` (MAC UL, RRC UE, NGAP, F1AP, E1AP, GTP-U, CU-CP, OFH). Build with
`CC=clang CXX=clang++ cmake -DENABLE_FUZZTESTS=ON -DENABLE_ASAN=ON -DENABLE_UBSAN=ON -DBUILD_TESTING=OFF ...` (Ubuntu needs
`libclang-rt-18-dev`), run a harness with its seed corpus, and import crash logs with
`python -m oran_soak.fuzz <target>.log --into register.json`.
First pass (OCUDU `dev` d2d42df, clang 18, ASan+UBSan, seed corpus): NGAP 8.2M runs, F1AP 11.6M, E1AP 12M, MAC UL ~0.7M,
RRC ~0.9M, CU-CP ~0.15M (about 10 to 20 min each): no crash, hang or OOM.
