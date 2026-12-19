"""Phone-attach tracer: reads gNB (and optionally Open5GS) logs and reports where an attach stopped.

It also records two registers for long-term tracking: failure signatures (where the RAN fails) and
lines that look like unsupported spec features (what the stack is missing).
"""

import json
import re
from dataclasses import dataclass, field

from .schemas import SCHEMA_VERSION

# Ordered attach stages. Each is (id, title, regex over a log line, what it means if the attach stops BEFORE it).
STAGES = [
    ("ng_setup", "NG Setup with AMF", r"NGSetupResponse",
     "gNB cannot reach the AMF or was rejected. Check amf address/port, PLMN and TAC match (`doctor`), Open5GS running."),
    ("rrc_setup_request", "Phone sent RRCSetupRequest", r"rrcSetupRequest",
     "Phone never completed random access. It may not see the cell (band unsupported by the phone, wrong SIM PLMN so it "
     "does not select 001/01, too little tx_gain), or PRACH is not heard (rx_gain, clock offset, distance)."),
    ("rrc_setup", "gNB sent RRCSetup", r"\bTx\b.*\brrcSetup\b|\brrcSetup\b(?!Request|Complete)",
     "gNB received the request but did not answer. See errors in the log around it."),
    ("rrc_setup_complete", "Phone sent RRCSetupComplete", r"rrcSetupComplete",
     "Phone did not accept RRCSetup: usually weak uplink or timing/CFO problems (try external clock, raise rx_gain)."),
    ("initial_ue", "gNB sent InitialUEMessage to AMF", r"InitialUEMessage",
     "RRC done but NAS never forwarded to the core. Check NGAP connection and logs."),
    ("dl_nas", "AMF answered (DownlinkNASTransport)", r"DownlinkNASTransport",
     "AMF did not answer the registration. Check the AMF log: unknown SUCI/IMSI means the SIM is not provisioned."),
    ("ul_nas", "Phone answered NAS (UplinkNASTransport)", r"UplinkNASTransport",
     "Phone did not respond to authentication. Ki/OPc or SIM PLMN mismatch is the usual cause."),
    ("security_mode", "RRC security mode complete", r"securityModeComplete",
     "Security mode failed after InitialContextSetup. Check NEA/NIA support in the AMF config."),
    ("ics_request", "AMF InitialContextSetupRequest", r"InitialContextSetupRequest",
     "Registration did not complete in the core; read the AMF log for the reject cause."),
    ("ue_capability", "UE capability information", r"ueCapabilityInformation",
     "Phone did not return capabilities; some phones are rejected for unsupported combinations."),
    ("ics_response", "InitialContextSetupResponse to AMF", r"InitialContextSetupResponse",
     "Context setup failed on the gNB side; look for errors after the security procedures."),
    ("pdu_session_setup_request", "AMF requested a PDU session (PDUSessionResourceSetupRequest)", r"PDUSessionResourceSetupRequest",
     "Registration finished but the phone never asked for a data session. Check the APN/DNN in the SIM or UE profile vs. the "
     "Open5GS subscriber, and that the phone sent Registration Complete and a PDU Session Establishment Request."),
    ("rrc_reconfig_complete", "RRCReconfigurationComplete", r"rrcReconfigurationComplete",
     "Phone rejected the radio configuration (PUCCH/CSI/SRS). Compare with another phone or band."),
    ("pdu_session", "PDU session set up", r"PDUSessionResourceSetupResponse",
     "No data session: check the UPF/SMF logs and the GTP-U path (N3)."),
]

# Known failure signatures: (regex, id, hint). Matched against gNB and core log lines.
SIGNATURES = [
    (r"NG Setup failed", "ng_setup_failed", "AMF rejected NG Setup: PLMN/TAC mismatch or unknown AMF."),
    (r"PRACH buffer pool depleted", "prach_overload", "PRACH processing is overloaded; check CPU governor."),
    (r"\b(late|underflow|overflow)\b.*(UHD|radio|sample)|\bL{2,}\b|\bU{2,}\b|\bO{2,}\b",
     "radio_underrun", "USB/CPU can't keep up with the B210: USB 3 link, CPU governor, close other loads."),
    (r"Cannot find (SUCI|IMSI)|No (Subscription|Subscriber)", "imsi_not_provisioned", "AMF doesn't know this IMSI: run `provision`."),
    (r"MAC failure|Synch failure|Authentication failure", "auth_failure", "Ki/OPc on the SIM don't match the Open5GS subscriber."),
    (r"Registration reject\s*\[?(\d+)", "registration_reject", "Core rejected the registration; the number is the 5GMM cause (TS 24.501 9.11.3.2)."),
    (r"Failed to create SCTP socket", "sctp_socket_failed",
     "The gNB cannot even create an SCTP socket, so this machine's kernel has no SCTP: `sudo modprobe sctp` "
     "(containers and some cloud kernels lack it). This is not the AMF's fault."),
    (r"Failed to establish N2 TNL connection to AMF on (\S+?)\.?\s*$", "amf_unreachable",
     "The gNB cannot open the N2 link to the AMF at the address in the log: check that the Open5GS AMF runs and listens "
     "there (`ss -lnx`/`ss -ln | grep 38412`) and that cu_cp.amf.addrs matches."),
    (r"Failed to bind socket \((\S+)\)\. Address already in use", "radio_port_in_use",
     "The ZMQ radio port is taken, usually by an earlier gNB or UE that is still running: `pkill gnb`, then retry."),
    (r"Unable to unpack complete NAS pdu|Decoding Failed \(5GS", "ue_nas_decode_failed",
     "The UE could not decode a NAS message from the core (seen with srsUE and a multi-TAC AMF config: keep one TAC)."),
    (r"UE did not request a PDU session", "no_pdu_session_request",
     "gNB released the UE because it never asked for a data session: APN/DNN mismatch or the phone did not finish registration."),
    (r"(?i)^(?!.*gNB-N2\[).*connection refused|SCTP.*(fail|abort)", "sctp_failed",
     "SCTP to the AMF failed: is Open5GS AMF running and listening, and does the kernel support SCTP (modprobe sctp)?"),
]

# Lines that suggest a spec feature the stack does not provide. Feeds the "missing features" register.
GAP_PATTERN = re.compile(r"(?i)\b(not (yet )?(implemented|supported)|unsupported|unknown (message|ie|cause)|unhandled)\b")

ERR_LEVEL = re.compile(r"\[(E|W)\]|\b(ERROR|WARNING)\b")


@dataclass
class Report:
    stages: list = field(default_factory=list)  # (id, title, reached)
    furthest: str = ""
    stopped_before: str = ""
    hint: str = ""
    signatures: dict = field(default_factory=dict)  # id -> {hint, count, example}
    spec_gaps: list = field(default_factory=list)
    errors: list = field(default_factory=list)

    @property
    def complete(self) -> bool:
        return not self.stopped_before


def analyse(lines: list[str]) -> Report:
    r = Report()
    reached = {sid: False for sid, *_ in STAGES}
    compiled = [(sid, re.compile(rx)) for sid, _, rx, _ in STAGES]
    sigs = [(re.compile(rx), sid, hint) for rx, sid, hint in SIGNATURES]
    gaps = set()
    for line in lines:
        for sid, rx in compiled:
            if not reached[sid] and rx.search(line):
                reached[sid] = True
        for rx, sid, hint in sigs:
            m = rx.search(line)
            if m:
                e = r.signatures.setdefault(sid, {"hint": hint, "count": 0, "example": line.strip()[:200]})
                e["count"] += 1
        if GAP_PATTERN.search(line):
            gaps.add(line.strip()[:200])
        if ERR_LEVEL.search(line) and len(r.errors) < 20:
            r.errors.append(line.strip()[:200])
    r.spec_gaps = sorted(gaps)[:50]
    for sid, title, _, hint in STAGES:
        r.stages.append((sid, title, reached[sid]))
        if reached[sid]:
            r.furthest = sid
        elif not r.stopped_before:
            r.stopped_before, r.hint = sid, hint
    return r


def format_report(r: Report) -> str:
    out = []
    for sid, title, ok in r.stages:
        out.append(f"[{'x' if ok else ' '}] {title}")
    if r.complete:
        out.append("\nFull attach with a PDU session was seen.")
    else:
        title = next(t for s, t, _ in r.stages if s == r.stopped_before)
        out.append(f"\nStopped before: {title}\n  Likely cause: {r.hint}")
    if r.signatures:
        out.append("\nKnown problems seen:")
        for sid, e in r.signatures.items():
            out.append(f"  - {sid} x{e['count']}: {e['hint']}\n      e.g. {e['example']}")
    if r.spec_gaps:
        out.append(f"\nPossible unsupported spec features ({len(r.spec_gaps)}), see --json for the register:")
        out += [f"  - {g}" for g in r.spec_gaps[:5]]
    return "\n".join(out)


def to_json(r: Report) -> str:
    return json.dumps({
        "kind": "trace",
        "schema_version": SCHEMA_VERSION,
        "complete": r.complete,
        "furthest_stage": r.furthest,
        "stopped_before": r.stopped_before,
        "hint": r.hint,
        "stages": [{"id": s, "title": t, "reached": ok} for s, t, ok in r.stages],
        "signatures": r.signatures,
        "possible_spec_gaps": r.spec_gaps,
        "recent_errors": r.errors,
    }, indent=2)
