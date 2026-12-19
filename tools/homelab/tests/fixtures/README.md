Real gNB logs captured from an OCUDU gnb binary (JSalenger/ocudu, ZMQ radio, 20 MHz n3, built with the
`--check_config` and SoapySDR changes) run in a cloud sandbox. Repeated retry lines were trimmed.

- `gnb_zmq_no_amf.log`: no Open5GS running. This sandbox kernel has no SCTP, so the first error is
  `Failed to create SCTP socket`. On a normal machine with SCTP and no AMF the failure text will differ
  (likely a connection error), so this fixture does not cover that case.
- `gnb_zmq_port_busy.log`: another process already holds the ZMQ tx port (2000).

No phone, srsUE or core network was available, so no log here goes past NG Setup.
