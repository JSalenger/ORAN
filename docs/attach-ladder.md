# Attach ladder: where did this UE's attach stop?

`oran-homelab ladder` reads the gNB's pcaps and logs and draws one message sequence per UE (UE, DU, CU-CP, CU-UP, AMF lanes).
It marks the row where the attach failed and says why, using the same stage list and failure signatures as `oran-homelab trace`.

```sh
oran-homelab render ...                      # the generated gNB config already enables the pcaps (/tmp/gnb_{ngap,f1ap,e1ap,mac}.pcap)
oran-homelab ladder --pcap /tmp/gnb_ngap.pcap --pcap /tmp/gnb_f1ap.pcap --pcap /tmp/gnb_e1ap.pcap --pcap /tmp/gnb_mac.pcap \
  --gnb-log /tmp/gnb.log --core-log /var/log/open5gs/amf.log --json ~/.oran-homelab/runs/ladder.json --svg-dir ladder/
oran-homelab dashboard                        # "Attach ladder" run, one SVG per UE; also a panel (plugins/attach_ladder.py)
```

Every input is optional. With only a log you get RRC and NGAP/F1AP lines; with only pcaps the RRC stages are inferred from
later evidence (an `InitialUEMessage` proves the RRC setup happened) and shown as inferred. Exit code 1 means a UE or an interface setup failed.

## What it reads

| Input | Gives |
|---|---|
| NGAP/F1AP/E1AP pcaps (OCUDU, link type 252) | message name, direction, UE ids, request/response/failure |
| MAC pcap (`mac_type: dlt` or `udp`) | Msg3 (CCCH) and Msg4 (contention resolution) |
| gNB log (`rrc_level: info`) | RRC messages, warnings and errors; NGAP/F1AP lines when there is no pcap for them |
| Open5GS log | AMF/SMF notes (reject causes, UE IP, NG reset) on the AMF lane |
| ordinary `tcpdump` pcap/pcapng of SCTP | NGAP/F1AP/E1AP by PPID, direction from the ports |

OCUDU pcaps hold the bare PDU, with no IP or SCTP headers, so the direction comes from the procedure (for example `InitialUEMessage`
is always gNB to AMF, and a response goes the other way). A message whose direction cannot be known (Reset, ErrorIndication) is drawn dashed.

The UE ids of the interfaces (NGAP ran/amf, F1AP cu/du, E1AP cp/up) are tied together through the gNB log's `ue= ran_ue= amf_ue= cu_ue= du_ue=`
fields and the AMF log. Where nothing ties them, equal numbers are assumed to be the same UE (OCUDU allocates them together) and the UE is marked `assumed same index`.
A log written in local time next to a UTC pcap is aligned automatically using the first message both contain (`clock_offset_s` in the JSON).

## How a failure is decided

For each UE the ladder reuses the trace stages. The first stage with no evidence is where it stopped, and the stage's hint is the likely cause.
It is also a failure when a procedure was answered with a Failure message, or the UE context was released before the PDU session came up
(the release row is then the marked one). Known log signatures (SCTP failure, MAC/auth failure, NAS decode failure, and so on) inside the UE's time window are added as evidence.
`NGSetupFailure`, `F1SetupFailure` and E1 setup failures are reported as setup failures, not per UE.

## Limits

- The ASN.1 reading is a header walk, not a full decoder: it names the procedure and reads the UE id IEs. It does not decode causes, so cause numbers still come from the logs.
- SCTP fragments are not reassembled (only matters for plain tcpdump captures).
- The decoder was written from the ASN.1 headers in OCUDU and tested on hand-built PDUs and the real logs in `tests/fixtures`. The CI attach job
  now runs it on real captures and prints the result in the job summary, so check that output before trusting a new OCUDU version.
