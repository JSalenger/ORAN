# oran-soak

Multi-UE soak/stress harness. It drives attach/detach churn plus periodic traffic against a gNB + core, watches for
crashes, assertion failures, attach/detach failures and throughput drops, and writes a **failure register** JSON that is a
superset of `oran-homelab trace --json` (same `signatures`, `possible_spec_gaps`, `stages` keys, plus `failures` and `soak`).

    python -m oran_soak scenarios/mock.toml --ues 8 --duration 300 --time-scale 100   # harness self-test, no RAN needed
    python -m oran_soak scenarios/zmq-srsue.toml --ues 4 --duration 3600 --json register.json   # real run

Backends: `mock` (simulated flaky RAN, used by tests) and `process` (spawns the gNB/core from the scenario and one UE
process per simulated UE, success is a regex on the UE log, detach is a signal). The same seed gives the same churn schedule.

Status: the `process` backend is untested against a real OCUDU/Open5GS/srsUE stack so far. srsUE's ZMQ link is
point-to-point, so more than one UE needs a broker between the gNB and the UEs: see the next section.

## Multi-UE over ZMQ without GNU Radio (`oran_soak/zmq_broker.py`)
A small Python broker (needs `pip install numpy pyzmq`) copies the gNB downlink to every active UE and sums the UE uplinks
into the gNB, with an optional per-UE path loss (`--pathloss-db 0,3,10`, or `--dl-pathloss-db` / `--ul-pathloss-db`).
A UE counts as active while it keeps pulling downlink, so UEs can start, stop and restart without restarting the broker; an
inactive UE adds nothing to the uplink. If a UE's tx stops answering for `ul_wait_s` its uplink block is replaced by silence.

    python oran_soak/zmq_broker.py --ues 4 --pathloss-db 0,3,6,10 --sample-rate 23.04e6 --stats-every 10

gNB: `tx_port=tcp://*:2000, rx_port=tcp://localhost:2001`. UE i: `rx_port=tcp://localhost:2100+i`, `tx_port=tcp://*:2200+i`
(all bases are flags). In a soak scenario add a `[broker]` table (`ues`, `pathloss_db`, `sample_rate`, `ue_rx_base`, `ue_tx_base`, ...);
the `process` backend then starts the broker first and fills `{ue_rx_port}` / `{ue_tx_port}` in the UE command and `conf_template`.
Checked against a real OCUDU gnb (`dev` d9877af, ZMQ, no_core, 20 MHz at 23.04 Msps) with the broker and two fake UEs (not srsUE,
which could not be built in the sandbox): the gnb connects, both UEs stay in lockstep with it for 20+ s with no timeouts or missing
uplink, and the gnb does not crash. Findings: the gnb sends downlink in blocks of 1 to 9 ms (multiples of 23040 samples), which the
broker forwards unchanged; the gnb's rx accepts any uplink block size, so `--block-samples` (1 ms by default) is safe. A burst of
about 90 RF `overflow` warnings appears in the first second after start, before any UE joins; they did not stop the run. Still
untested: real srsUE peers (attach, RRC), and long runs.

### In CI (`.github/workflows/attach.yml`, `ci/attach/run_soak.sh`)
After the single-phone attach, the workflow runs a soak in the same Docker stack: one OCUDU gNB, Open5GS, the broker and 2 to 4
srsUE processes (default 3, 300 s; `workflow_dispatch` inputs `soak_ues` and `soak_duration`), each UE in its own network
namespace with its own SIM and IP, attach/detach churn plus an iperf3 run through one attached UE every 20 s. The register
is written to `ci/attach/out/soak-register.json` (artifact `attach-logs`, and echoed in the job log between
`SOAK_REGISTER_JSON_BEGIN` and `SOAK_REGISTER_JSON_END`). The job fails on a gNB/core crash or assert, or if no UE attached at all;
other findings (warnings, failed attaches, throughput drops) are reported but do not gate yet.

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
