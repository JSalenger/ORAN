Real gNB logs captured from an OCUDU gnb binary (JSalenger/ocudu, ZMQ radio, 20 MHz n3, built with the
`--check_config` and SoapySDR changes) run in a cloud sandbox. Repeated retry lines were trimmed.

- `gnb_zmq_no_amf.log`: no Open5GS running. This sandbox kernel has no SCTP, so the first error is
  `Failed to create SCTP socket`. On a normal machine with SCTP and no AMF the failure text will differ
  (likely a connection error), so this fixture does not cover that case.
- `gnb_zmq_port_busy.log`: another process already holds the ZMQ tx port (2000).

No phone, srsUE or core network was available, so no log here goes past NG Setup.

`gnb_metrics_degrading.jsonl` is SYNTHETIC, not captured from a gNB: ten one-second scheduler reports in the shape that
OCUDU's `apps/helpers/metrics/json_generators/du_high/scheduler.cpp` writes (`cells[].cell_metrics` and `cells[].ue_list[]`),
for one UE that is healthy for six reports and then degrades (SNR drops below 0 dB, BLER rises, Msg3 failures and scheduler
errors start). The live monitor tests use it with `gnb_attach_ok.log`. Replace it with a real capture once a gNB has run with
`metrics.enable_json: true`.

`gnb_metrics_ci_attach.jsonl` is a REAL recording: the metrics the OCUDU gNB pushed over its remote-control WebSocket during the
CI attach job (ZMQ radio, one srsUE, 5 pings), one JSON message per line. The first line is the server's reply to
`metrics_subscribe`; the rest are DU and scheduler reports. Things it shows that the synthetic file does not: RSRP is exactly
0.0 dBFS on the virtual radio, `pusch_snr_db` and `pusch_rsrp_db` are absent/-99.9 in reports with no uplink traffic, and
per-report block counts are too small for a BLER (under 10).

`dashboard/soak/soak-06.json` is a REAL result, not synthetic: the CI soak of 2026-12-19 (OCUDU gNB, Open5GS, 3 srsUE processes
through the ZMQ broker, 300 s, `ci/attach/run_soak.sh`). 3 of 7 attaches succeeded, iperf3 through a UE measured 2.9 to 4.4 Mbit/s,
and the gNB logged RLF warnings for UEs that were stopped without a deregistration. The failed attaches are random-access failures of
the second and third UE, still under investigation. The other `soak-0N.json` files are synthetic.
