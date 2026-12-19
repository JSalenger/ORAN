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
