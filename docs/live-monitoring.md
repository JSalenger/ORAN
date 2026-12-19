# Live gNB monitoring

`oran-homelab dashboard --live` follows a running OCUDU gNB and shows, as it happens: attach progress per UE,
RSRP/SNR/CQI/BLER, throughput and alerts. Open `http://127.0.0.1:8765/live`. The overview also gets a "Live gNB"
panel (area "UEs and attach") that rolls the alerts into the setup health.

```
oran-homelab dashboard --live --gnb-log /tmp/gnb.log --metrics-json /tmp/gnb_metrics.json
```

- `--gnb-log` is the same log `trace` reads. It gives attach events, errors and the known failure signatures.
- `--metrics-json` is the gNB's JSON metrics (`metrics: enable_json: true` in the gNB config), one report per line,
  written to a file. Without it you still get attach state and alerts, but no signal quality or throughput.
- `--replay` reads both files from the start, to review a finished run. Without it only new lines are followed.

## Alerts

Per UE: DL/UL BLER (warn 10%, bad 30%, needs 10 blocks), uplink SNR (warn under 5 dB, bad at 0 dB or below), RSRP, CQI,
a UE stuck in one attach state for over 10 s, and a UE that never asked for a PDU session.
Per cell: growth of scheduler error indications, Msg3 failures/DTX and failed PDCCH allocations (held 30 s).
Log: known failure signatures (bad), other `[E]`/`[W]` lines and "not supported" lines (warn), and metrics that stop
while the log is still moving. Thresholds are the `THRESHOLDS` dict in `oran_homelab/live.py`.

## Not verified

The parser and alerts are tested against the real attach logs in `tests/fixtures` and a **synthetic** metrics file in the
shape `du_high/scheduler.cpp` writes. It has not been run against a gNB that writes its own JSON metrics, so the metrics
file location, RSRP thresholds and the BLER period behaviour need a check on a real run (the BLER is computed per
report period from `*_nof_ok` / `*_nof_nok`, which assumes those counters reset each report).
