# Items to revisit

Deferred work and known gaps, with enough context for a later session or contributor to pick each one up. Add an item
when you defer something, remove it when it is done. Links point at the OCUDU fork (`JSalenger/ocudu`) unless noted.

## Deferred on purpose

### GTP-U Error Indication handling (UPF sender verification)

<!-- tier: homelab -->

- **Gap:** when the UPF restarts or loses a tunnel it sends a GTP-U Error Indication. OCUDU only sends them and drops
  received ones (`lib/gtpu/gtpu_demux_impl.cpp`), so a phone can look attached while its data goes nowhere.
- **Wanted:** release the affected PDU session and tell the core (CU-UP sends E1AP Bearer Context Modification
  Required, which the CU-CP now handles, see below).
- **Why deferred:** the message is unauthenticated user-plane traffic. A forged one would knock sessions offline, so
  the sender must be verified before acting. Needed: a map from the UPF's TEID and address back to the UE and PDU
  session, a check that the source address is the configured UPF, and a path from the GTP-U demux through the CU-UP to
  E1AP. Jon chose to wait until it can be tested with a real core restart on a bench.
- **Context:** receiving side already exists in the CU-CP: [PR 13](https://github.com/JSalenger/ocudu/pull/13),
  [PR 15](https://github.com/JSalenger/ocudu/pull/15), [PR 17](https://github.com/JSalenger/ocudu/pull/17).

### DU: notify when a GBR flow is not met

<!-- tier: lab -->

- **Gap:** the DU never sends F1AP Notify. The scheduler does not compare delivered rate with the guaranteed rate.
- **Why deferred:** needs a new monitor with a rate window and hysteresis, which are policy choices.
- **Context:** the CU-CP side exists in [PR 16](https://github.com/JSalenger/ocudu/pull/16).

### SIB13 and SIB14 (sidelink) ASN.1

<!-- tier: niche -->

- Needs real sidelink V2X ASN.1 types generated in OCUDU first. Revisit if sidelink matters.

### SP and TCI activation MAC CEs

<!-- tier: lab -->

- Downlink CEs that the gNB sends. They need beam-management scheduling and RRC TCI-state configuration behind them,
  so encoders alone would be dead code. Listed as missing by the spec coverage scanner
  (`tools/spec_coverage`, [PR 3](https://github.com/JSalenger/ORAN/pull/3)).

### RRC Release cellReselectionPriorities

<!-- tier: later -->

- The RRC Release does not carry `cellReselectionPriorities`. Verify with a phone on a bench, when idle-mode cell
  reselection tuning is needed.

## Never run, or not run at scale

- **Soak test:** <!-- tier: lab --> the "Payload pool is empty" BSR discards are likely CPU starvation on the 4-core sandbox. Rerun the
  soak on a bigger machine.
- **Full attach:** <!-- tier: blocker --> the end-to-end attach with Open5GS and srsUE over ZMQ has never been run (the cloud sandbox has no
  MongoDB or Docker), so the tracer stages after NG Setup are untuned.
- **Hardware:** <!-- tier: blocker --> every hardware path is untested on a USRP B210 and on a real phone. That includes the B210 doctor and
  the homelab bundle in [PR 1](https://github.com/JSalenger/ORAN/pull/1).
- **Core and UE interop:** all OCUDU PRs from the spec-gap work (4, 7, 8, 10, 13, 15, 16, 17) were tested in unit
  tests only, not against a real core, DU, CU-UP or UE.

## Known limits of recent work

Track a new item by adding a `###` heading (deferred) or a `- **Name:** text` bullet (never run). Put `<!-- tier: blocker|homelab|lab|later|niche -->`
in it to say how much it matters; the gap dashboard (`oran-homelab gaps`) reads this file.

- Multiple Entry PHR decodes every entry as Type 1 ([PR 4](https://github.com/JSalenger/ocudu/pull/4)).
- NAS Non Delivery Indication only covers plain DL NAS Transport ([PR 8](https://github.com/JSalenger/ocudu/pull/8)).
- Bearer removal by the CU-UP does not update the DU's QoS flow list when only some flows of a DRB go
  ([PR 17](https://github.com/JSalenger/ocudu/pull/17)). The GBR notify reports every flow of the DRB without checking
  what the AMF asked for ([PR 16](https://github.com/JSalenger/ocudu/pull/16)).
- OCUDU's own CU-UP and DU never send the messages that PRs 13 to 17 handle, so those paths are only reached by tests.

## Other

- The `ORAN_READ_TOKEN` secret on the ocudu repo is still to be added by Jon.
- A patent and standards-licensing review needs a lawyer.
