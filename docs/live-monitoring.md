# Live gNB monitoring

`oran-homelab dashboard --live` follows a running OCUDU gNB and shows, as it happens: attach progress per UE,
RSRP/SNR/CQI/BLER, throughput and alerts. Open `http://127.0.0.1:8765/live`. The overview also gets a "Live gNB"
panel (area "UEs and attach") that rolls the alerts into the setup health.

The gNB does not write JSON metrics to a file. It serves them on its remote-control WebSocket, so enable that in the gNB config:

```yaml
metrics:
  enable_json: true     # also turns on the metrics subscription of the remote-control server
remote_control:
  enabled: true         # port 8001 on 127.0.0.1 by default
```

```
oran-homelab dashboard --live --gnb-log /tmp/gnb.log --metrics-ws
```

- `--gnb-log` is the same log `trace` reads. It gives attach events, errors and the known failure signatures.
- `--metrics-ws [HOST:PORT]` subscribes to the gNB's metrics (default `127.0.0.1:8001`) and reconnects if the gNB restarts.
  Without it you still get attach state and alerts, but no signal quality or throughput.
- `--metrics-json FILE` reads saved reports instead (one JSON object per line), and `--replay` reads the log and file from
  the start, to review a finished run.

## Alerts

Per UE: DL/UL BLER (warn 10%, bad 30%, needs 10 blocks), uplink SNR (warn under 5 dB, bad at 0 dB or below), RSRP, CQI,
a UE stuck in one attach state for over 10 s, and a UE that never asked for a PDU session.
Per cell: growth of scheduler error indications, Msg3 failures/DTX and failed PDCCH allocations (held 30 s).
Log: known failure signatures (bad), other `[E]`/`[W]` lines and "not supported" lines (warn), and metrics that stop
while the log is still moving. Thresholds are the `THRESHOLDS` dict in `oran_homelab/live.py`.

## Checked against the OCUDU source (jsalenger/ocudu, dev)

- Metrics reach clients as WebSocket text messages after `{"cmd": "metrics_subscribe"}` (`apps/services/remote_control`). Each
  report is two messages: the DU report (`{"timestamp", "du": {"du_high": {"f1ap": {"connected"}, ...}}}`) and the scheduler
  report (`{"timestamp", "cells": [{"cell_metrics": {...}, "ue_list": [...]}]}`). The monitor uses both.
- The per-UE counters (`dl_nof_ok`, `dl_nof_nok`, `ul_nof_ok`, `ul_nof_nok`) are reset after every report
  (`cell_metrics_handler.cpp`, `ue_metric_context::reset`), so BLER per report period is right. `dl_brate`/`ul_brate` are bit/s.
- `pusch_rsrp_db` is the mean of the PUSCH `ul_rsrp_dBFS` over the period (dB relative to full scale, never above 0), so the
  -70 dB warning level is a starting guess for a lab setup, not a standard value. Tune it in `THRESHOLDS`.

## Verified in CI, not on hardware

The WebSocket client and the parser ran against the real gNB in the CI attach job (ZMQ radio, one srsUE): the recording is
`tests/fixtures/gnb_metrics_ci_attach.jsonl`. Not covered: a real radio (B210) with real RSRP/SNR/BLER values, several UEs,
and heavy traffic. `gnb_metrics_degrading.jsonl` stays as a synthetic fixture so the alert thresholds have something to fire on.

## Recording and summary

The CI attach job (`.github/workflows/attach.yml`) records the gNB's metrics during the simulated attach to
`gnb_metrics.jsonl` (artifact `attach-logs`) and prints `oran-homelab live-summary --gnb-log LOG --metrics-json FILE`,
which replays a log and a recording through the monitor and prints UE states and alerts. Use the same command on any
finished run.
