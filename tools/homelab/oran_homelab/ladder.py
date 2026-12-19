"""Per-UE attach ladder: turns OCUDU pcaps and logs into message sequences and flags where each UE's attach failed.

Inputs (all optional, give at least one):
  - NGAP / F1AP / E1AP / MAC pcaps written by the gNB (`pcap:` section of the gNB config, see render.py)
  - the gNB log (RRC and NGAP/F1AP/E1AP message lines, warnings and errors)
  - core logs (Open5GS AMF/SMF lines are shown as notes on the core lane)
Output is a plain dict (`build`) that the dashboard and `ladder_svg` draw. Standard library only.

The pcaps carry only the bare PDU, so message names and UE ids come from a small ASN.1 PER walk (outer PDU header plus
the UE id information elements). It reads names, not content: a failed decode leaves the message unnamed rather than wrong.
"""

import re
import struct
from datetime import datetime, timezone

from . import pcapread, trace

LANES = ["UE", "DU", "CU-CP", "CU-UP", "AMF"]
LAYER_LANES = {"NGAP": ("CU-CP", "AMF"), "F1AP": ("DU", "CU-CP"), "E1AP": ("CU-CP", "CU-UP"), "MAC": ("UE", "DU"), "RRC": ("UE", "CU-CP")}

# Procedure code -> (name, side that starts it). Names and codes follow the OCUDU ASN.1 headers (include/ocudu/asn1/*/common.h).
# "a" = the first lane of LAYER_LANES (gNB / DU / CU-CP), "b" = the second, "" = either side.
NGAP = {0: ("AMFConfigurationUpdate", "b"), 1: ("AMFStatusIndication", "b"), 2: ("CellTrafficTrace", "a"), 3: ("DeactivateTrace", "b"),
        4: ("DownlinkNASTransport", "b"), 5: ("DownlinkNonUEAssociatedNRPPaTransport", "b"), 6: ("DownlinkRANConfigurationTransfer", "b"),
        7: ("DownlinkRANStatusTransfer", "b"), 8: ("DownlinkUEAssociatedNRPPaTransport", "b"), 9: ("ErrorIndication", ""), 10: ("HandoverCancel", "a"),
        11: ("HandoverNotification", "a"), 12: ("HandoverPreparation", "a"), 13: ("HandoverResourceAllocation", "b"), 14: ("InitialContextSetup", "b"),
        15: ("InitialUEMessage", "a"), 16: ("LocationReportingControl", "b"), 17: ("LocationReportingFailureIndication", "a"), 18: ("LocationReport", "a"),
        19: ("NASNonDeliveryIndication", "a"), 20: ("NGReset", ""), 21: ("NGSetup", "a"), 22: ("OverloadStart", "b"), 23: ("OverloadStop", "b"), 24: ("Paging", "b"),
        25: ("PathSwitchRequest", "a"), 26: ("PDUSessionResourceModify", "b"), 27: ("PDUSessionResourceModifyIndication", "a"),
        28: ("PDUSessionResourceRelease", "b"), 29: ("PDUSessionResourceSetup", "b"), 30: ("PDUSessionResourceNotify", "a"), 31: ("PrivateMessage", ""),
        32: ("PWSCancel", "b"), 33: ("PWSFailureIndication", "a"), 34: ("PWSRestartIndication", "a"), 35: ("RANConfigurationUpdate", "a"),
        36: ("RerouteNASRequest", "b"), 37: ("RRCInactiveTransitionReport", "a"), 38: ("TraceFailureIndication", "a"), 39: ("TraceStart", "b"),
        40: ("UEContextModification", "b"), 41: ("UEContextRelease", "b"), 42: ("UEContextReleaseRequest", "a"), 43: ("UERadioCapabilityCheck", "b"),
        44: ("UERadioCapabilityInfoIndication", "a"), 45: ("UETNLABindingRelease", "b"), 46: ("UplinkNASTransport", "a"),
        47: ("UplinkNonUEAssociatedNRPPaTransport", "a"), 48: ("UplinkRANConfigurationTransfer", "a")}
F1AP = {0: ("Reset", ""), 1: ("F1Setup", "a"), 2: ("ErrorIndication", ""), 3: ("GNBDUConfigurationUpdate", "a"), 4: ("GNBCUConfigurationUpdate", "b"),
        5: ("UEContextSetup", "b"), 6: ("UEContextRelease", "b"), 7: ("UEContextModification", "b"), 8: ("UEContextModificationRequired", "a"),
        10: ("UEContextReleaseRequest", "a"), 11: ("InitialULRRCMessageTransfer", "a"), 12: ("DLRRCMessageTransfer", "b"), 13: ("ULRRCMessageTransfer", "a"),
        14: ("PrivateMessage", ""), 15: ("UEInactivityNotification", "a"), 16: ("GNBDUResourceCoordination", "b"), 17: ("SystemInformationDeliveryCommand", "b"),
        18: ("Paging", "b"), 19: ("Notify", "a"), 24: ("GNBDUStatusIndication", "a"), 25: ("RRCDeliveryReport", "a"), 26: ("F1Removal", "a"),
        38: ("AccessAndMobilityIndication", "a"), 39: ("AccessSuccess", "a")}
E1AP = {0: ("Reset", ""), 1: ("ErrorIndication", ""), 2: ("PrivateMessage", ""), 3: ("GNBCUUPE1Setup", "b"), 4: ("GNBCUCPE1Setup", "a"),
        5: ("GNBCUUPConfigurationUpdate", "b"), 6: ("GNBCUCPConfigurationUpdate", "a"), 7: ("E1Release", ""), 8: ("BearerContextSetup", "a"),
        9: ("BearerContextModification", "a"), 10: ("BearerContextModificationRequired", "b"), 11: ("BearerContextRelease", "a"),
        12: ("BearerContextReleaseRequest", "b"), 13: ("BearerContextInactivityNotification", "b"), 14: ("DLDataNotification", "b"),
        15: ("DataUsageReport", "b"), 17: ("GNBCUUPStatusIndication", "b"), 18: ("ULDataNotification", "b")}
PROCS = {"ngap": ("NGAP", NGAP), "f1ap": ("F1AP", F1AP), "e1ap": ("E1AP", E1AP)}
OUTCOME = ["", "Response", "Failure"]  # suffix per PDU choice: initiatingMessage, successfulOutcome, unsuccessfulOutcome
# UE id information elements: (ie id) -> (id kind, bits of the PER length field of the integer)
UE_IES = {"ngap": {10: ("amf", 3), 85: ("ran", 2)}, "f1ap": {40: ("cu", 2), 41: ("du", 2)}, "e1ap": {2: ("cp", 2), 3: ("up", 2)}}
# Procedures that are answered with a Response/Failure message of the same name when they are not one-way.
ONE_WAY = {("ngap", n) for n in (4, 15, 46, 42, 9, 2, 3, 5, 6, 7, 8, 11, 16, 17, 18, 19, 22, 23, 24, 30, 31, 33, 34, 36, 37, 38, 39, 44, 45, 47, 48, 1, 10)} | \
          {("f1ap", n) for n in (2, 10, 11, 12, 13, 14, 15, 17, 18, 19, 24, 25, 38, 39)} | {("e1ap", n) for n in (1, 2, 12, 13, 14, 15, 17, 18)}
# Initiating messages that are answered with a differently named message (NGAP UEContextRelease: Command / Complete).
RENAMED = {("ngap", 41): ("UEContextReleaseCommand", "UEContextReleaseComplete"), ("ngap", 14): ("InitialContextSetupRequest", "InitialContextSetupResponse"),
           ("ngap", 29): ("PDUSessionResourceSetupRequest", "PDUSessionResourceSetupResponse"), ("ngap", 26): ("PDUSessionResourceModifyRequest", "PDUSessionResourceModifyResponse"),
           ("ngap", 28): ("PDUSessionResourceReleaseCommand", "PDUSessionResourceReleaseResponse"), ("ngap", 40): ("UEContextModificationRequest", "UEContextModificationResponse"),
           ("ngap", 21): ("NGSetupRequest", "NGSetupResponse"), ("ngap", 5): ("DownlinkNonUEAssociatedNRPPaTransport", ""),
           ("f1ap", 1): ("F1SetupRequest", "F1SetupResponse"), ("f1ap", 5): ("UEContextSetupRequest", "UEContextSetupResponse"),
           ("f1ap", 6): ("UEContextReleaseCommand", "UEContextReleaseComplete"), ("f1ap", 7): ("UEContextModificationRequest", "UEContextModificationResponse"),
           ("f1ap", 8): ("UEContextModificationRequired", "UEContextModificationConfirm"), ("f1ap", 4): ("GNBCUConfigurationUpdate", "GNBCUConfigurationUpdateAcknowledge"),
           ("f1ap", 3): ("GNBDUConfigurationUpdate", "GNBDUConfigurationUpdateAcknowledge")}
FAIL_NAMES = {("ngap", 21): "NGSetupFailure", ("f1ap", 1): "F1SetupFailure", ("e1ap", 3): "GNBCUUPE1SetupFailure", ("e1ap", 4): "GNBCUCPE1SetupFailure",
              ("ngap", 14): "InitialContextSetupFailure", ("ngap", 29): "PDUSessionResourceSetupFailure"}
MAX_EVENTS_PER_UE = 600
DEDUPE_S = 0.002


def _length(d: bytes, i: int):
    """PER length determinant at d[i]; returns (length, next index) or None for fragmented or truncated data."""
    if i >= len(d):
        return None
    b = d[i]
    if b < 0x80:
        return b, i + 1
    if b < 0xC0 and i + 1 < len(d):
        return ((b & 0x3F) << 8) | d[i + 1], i + 2
    return None


def decode_pdu(proto: str, d: bytes) -> dict | None:
    """Outer PDU of NGAP/F1AP/E1AP: {code, choice, name, ids}. None when the bytes are not a plausible PDU."""
    table = PROCS[proto][1]
    # NGAP-PDU and E1AP-PDU are extensible CHOICEs of 3 (ext bit, then 2 bits); F1AP-PDU has 4 alternatives and no extension bit (2 bits).
    f1 = proto == "f1ap"
    if len(d) < 4 or d[0] & (0x3F if f1 else 0x9F):
        return None
    choice, code = (d[0] >> (6 if f1 else 5)) & 3, d[1]
    if choice > 2:
        return None
    got = _length(d, 3)
    if got is None or got[1] + got[0] > len(d) + 0:
        return None
    ids = {}
    try:
        v = d[got[1]:got[1] + got[0]]
        count = struct.unpack_from(">H", v, 1)[0]
        i = 3
        for _ in range(count):
            ie = struct.unpack_from(">H", v, i)[0]
            ln = _length(v, i + 3)
            if ln is None:
                break
            start = i + 3 + (ln[1] - (i + 3))
            val = v[start:start + ln[0]]
            if ie in UE_IES[proto] and val:
                kind, bits = UE_IES[proto][ie]
                n = (val[0] >> (8 - bits)) + 1
                if len(val) >= 1 + n:
                    ids[kind] = int.from_bytes(val[1:1 + n], "big")
            i = start + ln[0]
    except (struct.error, IndexError):
        pass
    base, side = table.get(code, (f"Procedure{code}", ""))
    name = base
    if (proto, code) in RENAMED:
        req, ok = RENAMED[(proto, code)]
        name = req if choice == 0 else (ok or base) if choice == 1 else FAIL_NAMES.get((proto, code), base + "Failure")
    elif choice == 1:
        name = base + ("Response" if (proto, code) not in ONE_WAY else "")
    elif choice == 2:
        name = FAIL_NAMES.get((proto, code), base + "Failure")
    return {"code": code, "choice": choice, "name": name, "side": side, "ids": ids, "known": code in table}


def _mac_walk(d: bytes, uplink: bool) -> list[str]:
    """Names the interesting MAC sub-PDUs (Msg3 CCCH, contention resolution identity, TA command) of one MAC PDU."""
    out: list[str] = []
    i = 0
    fixed = {62: 6, 61: 1, 60: 0, 59: 3, 58: 1, 57: 1, 56: 0, 55: 0, 54: 0}
    ul_fixed = {63: 0, 62: 1, 61: 1, 60: 2, 59: 2, 58: 1, 57: 1, 56: 2, 55: 3}
    while i < len(d) and len(out) < 8:
        lcid = d[i] & 0x3F
        if lcid >= 53 or (uplink and lcid == 52) or (not uplink and lcid >= 46):
            size = (ul_fixed if uplink else fixed).get(lcid)
            if lcid == 52 and uplink:
                out.append("CCCH")
                size = 0
                break
            if lcid == 62 and not uplink:
                out.append("ContentionResolution")
            elif lcid == 61 and not uplink:
                out.append("TimingAdvance")
            if lcid == 63 or size is None:
                break
            i += 1 + size
            continue
        if lcid == 0 and uplink:
            out.append("CCCH")
        elif lcid == 0:
            out.append("CCCH")
        elif lcid <= 32:
            out.append(f"LCID{lcid}")
        if d[i] & 0x40:
            if i + 2 >= len(d):
                break
            size = struct.unpack_from(">H", d, i + 1)[0]
            i += 3 + size
        else:
            if i + 1 >= len(d):
                break
            i += 2 + d[i + 1]
    return out


def decode_mac(payload: bytes) -> dict | None:
    """OCUDU mac-nr framing: radio, direction, RNTI type, then tag/value options up to the 0x01 payload tag."""
    if len(payload) < 4:
        return None
    direction = payload[1]
    i, ctx = 3, {}
    while i < len(payload):
        tag = payload[i]
        i += 1
        if tag == 0x01:
            break
        sizes = {0x02: 2, 0x03: 2, 0x04: 2, 0x05: 1, 0x06: 1}
        n = sizes.get(tag)
        if n is None or i + n > len(payload):
            return None
        ctx[tag] = int.from_bytes(payload[i:i + n], "big")
        i += n
    else:
        return None
    ue = ctx.get(0x03)
    # ueid 8192 is OCUDU's INVALID_DU_UE_INDEX (a RNTI with no UE yet)
    return {"uplink": direction == 0, "rnti_type": payload[2], "rnti": ctx.get(0x02), "du_ue": (ue - 1) if ue is not None and 0 < ue < 8192 else None,
            "subpdus": _mac_walk(payload[i:], direction == 0), "len": len(payload) - i}


# ---- log parsing -------------------------------------------------------------------------------------------------

GNB_LINE = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?)\s+\[([A-Z0-9 -]+?)\s*\]\s+\[(\w)\]\s+(.*)$")
CORE_LINE = re.compile(r"^(\d\d)/(\d\d) (\d\d:\d\d:\d\d(?:\.\d+)?): \[(\w+)\] (\w+): (.*)$")
KV = re.compile(r"\b(ue|ran_ue|amf_ue|cu_ue|du_ue|du|c-rnti)=(0x[0-9a-fA-F]+|\d+)")
PDU_LINE = re.compile(r"\b(Tx|Rx) PDU\b[^:]*:\s*(\w+)")
RRC_LINE = re.compile(r"\b(CCCH|DCCH)\s+(UL|DL)\s+(\w+)")


def _ts(s: str, tz: float) -> float:
    return datetime.strptime(s[:26], "%Y-%m-%dT%H:%M:%S.%f" if "." in s else "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).timestamp() - tz * 3600


def _kv(line: str) -> dict:
    return {k: int(v, 0) for k, v in KV.findall(line)}


def parse_gnb_log(lines: list[str], tz: float = 0.0, have: frozenset = frozenset()) -> list[dict]:
    """RRC messages, NGAP/F1AP/E1AP PDU lines (only for protocols without a pcap) and warnings/errors from a gNB log."""
    ev = []
    for n, line in enumerate(lines):
        m = GNB_LINE.match(line)
        if not m:
            continue
        ts, mod, lvl, msg = m.groups()
        try:
            t = _ts(ts, tz)
        except ValueError:
            continue
        kv = _kv(msg)
        base = {"t": t, "src": "log", "seq": n, "kv": kv, "text": line.strip()[:240]}
        if mod == "RRC":
            r = RRC_LINE.search(msg)
            if r:
                ch, d, name = r.groups()
                ev.append({**base, "layer": "RRC", "label": name, "channel": ch, "frm": "UE" if d == "UL" else "CU-CP", "to": "CU-CP" if d == "UL" else "UE", "kind": "msg"})
                continue
        p = PDU_LINE.search(msg)
        if p and mod.rstrip().endswith(("NGAP", "F1", "E1")) or (p and mod in ("NGAP",)):
            layer = "NGAP" if "NGAP" in mod else "F1AP" if "F1" in mod else "E1AP" if "E1" in mod else None
            if layer and layer.lower() not in have:
                io, name = p.groups()
                a, b = LAYER_LANES[layer]
                if layer == "NGAP":
                    frm, to = (a, b) if io == "Tx" else (b, a)
                elif layer == "F1AP":
                    if io != "Tx":  # a PDU is logged by both ends; keep the sender's line
                        continue
                    frm, to = (a, b) if mod.startswith("DU") else (b, a)
                else:
                    if io != "Tx":
                        continue
                    frm, to = (a, b) if mod.startswith("CU-CP") else (b, a)
                ev.append({**base, "layer": layer, "label": name, "frm": frm, "to": to, "kind": "msg"})
            continue
        if lvl in ("E", "W") and not any(s in msg for s in ("real-time priority", "epoll", "stdin handler")):
            ev.append({**base, "layer": "NOTE", "label": msg[:160], "frm": "CU-CP", "to": "CU-CP", "kind": "note", "level": lvl})
    return ev


def parse_core_log(lines: list[str], year: int, tz: float = 0.0) -> list[dict]:
    """Open5GS lines worth showing: registration/NAS reject, session IP, NG reset, errors. Shown on the AMF lane."""
    ev = []
    interesting = re.compile(r"(?i)reject|Cause\[|UE SUPI|NGReset|Unknown UE|ERROR|Cannot find|Registration|authentication|Security mode|PDU session|RAN_UE_NGAP_ID")
    for n, line in enumerate(lines):
        m = CORE_LINE.match(re.sub(r"\x1b\[[0-9;]*m", "", line).strip())
        if not m:
            continue
        mo, dy, tm, nf, lvl, msg = m.groups()
        if not (lvl in ("ERROR", "WARNING", "FATAL") or interesting.search(msg)):
            continue
        try:
            t = datetime.strptime(f"{year}-{mo}-{dy} {tm}", "%Y-%m-%d %H:%M:%S.%f").replace(tzinfo=timezone.utc).timestamp() - tz * 3600
        except ValueError:
            continue
        ids = {"ngap:ran" if k.startswith("RAN") else "ngap:amf": int(v) for k, v in re.findall(r"\b(RAN_UE_NGAP_ID|AMF_UE_NGAP_ID)\[(\d+)\]", msg)}
        msg = re.sub(r"\s*\(\.\./src/[^)]*\)\s*$", "", msg).strip()
        ev.append({"t": t, "src": "log", "seq": n, "layer": "CORE", "label": f"{nf}: {msg}"[:160], "frm": "AMF", "to": "AMF", "kind": "note",
                   "level": "E" if lvl in ("ERROR", "FATAL") else "W" if lvl == "WARNING" else "I", "kv": {}, "ids": ids, "text": line.strip()[:240]})
    return ev


# ---- assembling --------------------------------------------------------------------------------------------------

class _UF:
    def __init__(self):
        self.p = {}

    def find(self, x):
        self.p.setdefault(x, x)
        while self.p[x] != x:
            self.p[x] = self.p[self.p[x]]
            x = self.p[x]
        return x

    def union(self, a, b):
        self.p[self.find(a)] = self.find(b)


def pcap_events(packets: list[pcapread.Packet]) -> list[dict]:
    ev: list[dict] = []
    seen: dict[tuple, float] = {}
    for pk in packets:
        if pk.proto in PROCS:
            layer, _ = PROCS[pk.proto]
            d = decode_pdu(pk.proto, pk.payload)
            if not d:
                continue
            key = (pk.proto, pk.payload)
            if key in seen and pk.t - seen[key] < DEDUPE_S:  # CU and DU captures can both hold one PDU
                continue
            seen[key] = pk.t
            a, b = LAYER_LANES[layer]
            side = d["side"]
            if "to_server" in pk.meta and pk.meta["to_server"] is not None:  # real capture: the port tells the direction
                src_is_a = (not pk.meta["to_server"]) if pk.proto == "e1ap" else pk.meta["to_server"]  # E1: the CU-UP dials the CU-CP
            elif side in ("a", "b"):
                src_is_a = (side == "a") == (d["choice"] == 0)
            else:
                src_is_a = None
            frm, to = (a, b) if src_is_a in (True, None) else (b, a)
            ev.append({"t": pk.t, "src": "pcap", "layer": layer, "label": d["name"], "frm": frm, "to": to, "kind": "msg", "choice": d["choice"],
                       "proc": d["code"], "known": d["known"], "ids": {f"{pk.proto}:{k}": v for k, v in d["ids"].items()}, "dir_assumed": src_is_a is None, "kv": {}})
        elif pk.proto == "mac-nr":
            m = decode_mac(pk.payload)
            if not m or not m["subpdus"]:
                continue
            labels = [s for s in m["subpdus"] if s in ("CCCH", "ContentionResolution", "TimingAdvance")]
            if not labels:
                continue
            name = {"CCCH": "Msg3 (CCCH SDU)" if m["uplink"] else "DL CCCH PDU (RRC setup)", "ContentionResolution": "Msg4 (contention resolution)", "TimingAdvance": "Timing advance command"}[labels[0]]
            ev.append({"t": pk.t, "src": "pcap", "layer": "MAC", "label": name, "frm": "UE" if m["uplink"] else "DU", "to": "DU" if m["uplink"] else "UE", "kind": "msg",
                       "rnti": m["rnti"], "ids": {} if m["du_ue"] is None else {"mac:du": m["du_ue"]}, "kv": {"c-rnti": m["rnti"]} if m["rnti"] else {}})
    return ev


def _align(pev: list[dict], lev: list[dict]) -> float:
    """Clock offset to add to log times so they line up with the pcap (covers a local-time log next to an epoch pcap)."""
    for name in ("NGSetupRequest", "InitialUEMessage", "F1SetupRequest"):
        a = next((e["t"] for e in pev if e["label"] == name), None)
        b = next((e["t"] for e in lev if e["label"] == name and e["layer"] in ("NGAP", "F1AP")), None)
        if a is not None and b is not None:
            return a - b
    return 0.0


STAGE_RX = [(sid, title, re.compile(rx), hint) for sid, title, rx, hint in trace.STAGES]
RRC_ONLY = {"rrc_setup_request", "rrc_setup", "rrc_setup_complete", "security_mode", "ue_capability", "rrc_reconfig_complete"}
GLOBAL_FAILS = {"NGSetupFailure": ("ng_setup_failed", "The AMF rejected NG Setup (NGSetupFailure): PLMN or TAC does not match the AMF, or the AMF does not know this gNB."),
                "F1SetupFailure": ("f1_setup_failed", "The CU-CP rejected F1 Setup: check the DU cell PLMN/TAC and the CU-CP F1 settings."),
                "GNBCUUPE1SetupFailure": ("e1_setup_failed", "The CU-CP rejected E1 Setup from the CU-UP."),
                "GNBCUCPE1SetupFailure": ("e1_setup_failed", "The CU-UP rejected E1 Setup from the CU-CP.")}


def _label(e: dict) -> str:
    return f"{e['layer']} {e['label']}" if e["layer"] not in ("NOTE", "CORE") else e["label"]


def build(pcaps: list[str] | None = None, gnb_log: list[str] | None = None, core_logs: list[list[str]] | None = None,
          log_utc_offset_hours: float = 0.0, year: int | None = None, label: str = "") -> dict:
    pcaps, core_logs = pcaps or [], core_logs or []
    packets: list[pcapread.Packet] = []
    sources: dict = {"pcaps": [], "gnb_log": bool(gnb_log), "core_logs": len(core_logs)}
    for p in pcaps:
        got = pcapread.read_packets(p)
        packets += got
        sources["pcaps"].append({"file": p.rsplit("/", 1)[-1], "packets": len(got), "protocols": sorted({g.proto for g in got})})
    packets.sort(key=lambda x: x.t)
    pev = pcap_events(packets)
    have = frozenset(g.proto for g in packets if g.proto in PROCS)
    lev = parse_gnb_log(gnb_log or [], log_utc_offset_hours, have) if gnb_log else []
    offset = _align(pev, parse_gnb_log(gnb_log or [], log_utc_offset_hours, frozenset())) if (pev and lev) else 0.0
    if not year:
        year = datetime.fromtimestamp(pev[0]["t"] if pev else (lev[0]["t"] if lev else 0), timezone.utc).year if (pev or lev) else datetime.now(timezone.utc).year
    cev = []
    for lines in core_logs:
        cev += parse_core_log(lines, year, log_utc_offset_hours)
    for e in lev + cev:
        e["t"] += offset
    events = sorted(pev + lev + cev, key=lambda e: (e["t"], e["src"] != "pcap", e.get("seq", 0)))
    if not events:
        return {"kind": "attach_ladder", "label": label, "sources": sources, "lanes": LANES, "ues": [], "setup": [], "clock_offset_s": offset, "summary": {"ues": 0, "complete": 0, "failed": 0}, "error": "no recognisable messages in the inputs"}

    # Link the id spaces (NGAP ran/amf, F1AP cu/du, E1AP cp/up, log ue index, C-RNTI) into UEs.
    uf = _UF()
    for e in events:
        toks = [(k, v) for k, v in (e.get("ids") or {}).items()]
        kv = e.get("kv") or {}
        if "ue" in kv:
            toks.append(("ue", kv["ue"]))
        for src, key in (("ran_ue", "ngap:ran"), ("amf_ue", "ngap:amf"), ("cu_ue", "f1ap:cu"), ("du_ue", "f1ap:du")):
            if src in kv:
                toks.append((key, kv[src]))
        if "c-rnti" in kv and kv["c-rnti"]:
            toks.append(("rnti", kv["c-rnti"]))
        toks = [("f1ap:du", v) if k == "mac:du" else (k, v) for k, v in toks]
        e["_toks"] = toks
        for t in toks[1:]:
            uf.union(toks[0], t)
    assumed = False
    # Identity fallback: OCUDU hands out ran_ue/cu_ue/du_ue/cp_ue ids in step with the UE index, so equal numbers belong together.
    # Only used for id groups that nothing else tied together, and reported as "assumed".
    by_num: dict[int, set] = {}
    for e in events:
        for t in e["_toks"]:
            if t[0] in ("ngap:ran", "f1ap:cu", "f1ap:du", "e1ap:cp", "ue"):
                by_num.setdefault(t[1], set()).add(uf.find(t))
    for found in by_num.values():
        roots = list(found)
        for r in roots[1:]:
            if uf.find(r) != uf.find(roots[0]):
                uf.union(roots[0], r)
                assumed = True
    # RNTI-only events (MAC without ids): join the UE that owns the C-RNTI.
    groups: dict[tuple, list[dict]] = {}
    setup: list[dict] = []
    for e in events:
        if not e["_toks"]:
            (setup if e["kind"] == "msg" else groups.setdefault(("loose",), [])).append(e)
            continue
        groups.setdefault(uf.find(e["_toks"][0]), []).append(e)
    loose = groups.pop(("loose",), [])
    # A group made only of MAC events (random access of a UE that never got further, or a stray TA command) is not a UE:
    # fold it into the UE whose time window holds it, otherwise keep it as a cell-level event.
    real = {k: v for k, v in groups.items() if any(e["layer"] != "MAC" for e in v)}
    for k, v in groups.items():
        if k not in real:
            host = next((r for r in real.values() if r[0]["t"] - 2 <= v[0]["t"] <= r[-1]["t"] + 2), None)
            (host if host is not None else setup).extend(v)
    groups = real
    t_end = events[-1]["t"]
    ues: list[dict] = []
    for root, evs in groups.items():
        ids: dict = {}
        for e in evs:
            for k, v in e["_toks"]:
                ids.setdefault(k, v)
        ues.append({"_evs": evs, "ids": ids})
    ues.sort(key=lambda u: u["_evs"][0]["t"])
    # Notes without a UE (core/gNB lines that mention no id) go to the UE whose time window holds them, if exactly one does.
    for e in loose:
        hit = [u for u in ues if u["_evs"][0]["t"] - 1 <= e["t"] <= u["_evs"][-1]["t"] + 2]
        if len(hit) == 1:
            hit[0]["_evs"].append(e)
        else:
            setup.append(e)
    sig_lines = [(e["t"], e["text"]) for e in events if e.get("text")]
    ng_ok = any(e["label"] == "NGSetupResponse" for e in events)
    out = []
    for n, u in enumerate(ues):
        out.append(_analyse_ue(n, u, sig_lines, t_end, ng_ok, assumed))
    gfail = [e for e in setup if e["kind"] == "msg" and e.get("choice") == 2 and e["label"] in GLOBAL_FAILS]
    setup_fail = [{"signature": GLOBAL_FAILS[e["label"]][0], "why": GLOBAL_FAILS[e["label"]][1], "message": e["label"]} for e in gfail]
    t0 = events[0]["t"]
    return {"kind": "attach_ladder", "label": label, "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "t0": t0, "clock_offset_s": round(offset, 3),
            "sources": sources, "lanes": LANES, "setup": [_ev_out(e, t0) for e in sorted(setup, key=lambda e: e["t"])][:200], "setup_failures": setup_fail, "ng_setup_ok": ng_ok,
            "ues": out, "summary": {"ues": len(out), "complete": sum(u["outcome"] == "complete" for u in out), "failed": sum(u["outcome"] == "failed" for u in out) + len(setup_fail),
                                    "ng_setup_ok": ng_ok}}


def _ev_out(e: dict, t0: float) -> dict:
    o = {"t": round(e["t"] - t0, 6), "layer": e["layer"], "label": e["label"], "frm": e["frm"], "to": e["to"], "kind": e["kind"], "src": e["src"]}
    for k in ("level", "dir_assumed"):
        if e.get(k):
            o[k] = e[k]
    if e.get("choice") == 2:
        o["failure"] = True
    if e.get("rnti"):
        o["rnti"] = f"0x{e['rnti']:04x}"
    return o


def _analyse_ue(n: int, u: dict, sig_lines, t_end: float, ng_ok: bool, assumed: bool) -> dict:
    evs = sorted(u["_evs"], key=lambda e: (e["t"], e["src"] != "pcap", e.get("seq", 0)))
    t0 = evs[0]["t"]
    msgs = [e for e in evs if e["kind"] == "msg"]
    reached, first = {}, {}
    for i, e in enumerate(evs):
        if e["kind"] != "msg" or e.get("choice") == 2:
            continue
        for sid, _, rx, _ in STAGE_RX:
            if sid not in reached and rx.search(e["label"]):
                reached[sid], first[sid] = "seen", i
    rrc_seen = any(e["layer"] == "RRC" for e in evs)
    order = [s for s, *_ in STAGE_RX]
    if ng_ok or len(reached) > 0:  # NG Setup is per gNB: a UE that got as far as the AMF proves it
        reached.setdefault("ng_setup", "seen")
    for k, sid in enumerate(order):  # RRC stages that only a log can show: infer them from later pcap evidence
        if sid in RRC_ONLY and sid not in reached and not rrc_seen and any(s in reached for s in order[k + 1:]):
            reached[sid] = "inferred"
    stages = [{"id": sid, "title": title, "reached": sid in reached, "inferred": reached.get(sid) == "inferred"} for sid, title, _, _ in STAGE_RX]
    stop = next((s for s in stages if not s["reached"] and (rrc_seen or s["id"] not in RRC_ONLY)), None)  # without RRC lines those stages cannot be judged
    fails = [(i, e) for i, e in enumerate(evs) if e["kind"] == "msg" and e.get("choice") == 2]
    releases = [(i, e) for i, e in enumerate(evs) if e["kind"] == "msg" and re.search(r"UEContextRelease(Request|Command)", e["label"])]
    last = evs[-1]["t"]
    why, evidence, fail_at = [], [], None
    if stop:
        hint = next(h for s, _, _, h in STAGE_RX if s == stop["id"])
        prev = max((first[s["id"]] for s in stages if s["reached"] and s["id"] in first), default=None)
        fail_at = min(len(evs) - 1, (prev + 1) if prev is not None else 0)
        why.append(f"Stopped before: {stop['title']}. {hint}")
    for i, e in fails:
        fail_at = i if fail_at is None or i < fail_at else fail_at
        why.append(f"{e['layer']} {e['label']}: the peer rejected the procedure.")
    rel_early = [(i, e) for i, e in releases if stop]
    if rel_early:
        i, e = rel_early[0]
        why.append(f"The UE context was released ({e['layer']} {e['label']}) before the attach finished; the log lines near it name the cause.")
        fail_at = i  # the release is the clearest place to point at
    lo, hi = t0 - 1, last + 2
    seen = set()
    for t, line in sig_lines:
        if lo <= t <= hi:
            for rx, sid, h in [(re.compile(r), s, hh) for r, s, hh in trace.SIGNATURES]:
                if rx.search(line) and sid not in seen:
                    seen.add(sid)
                    why.append(f"{sid}: {h}")
                    evidence.append(line[:200])
    notes = [e for e in evs if e["kind"] == "note" and e.get("level") in ("E", "W")]
    evidence += [e["text"][:200] for e in notes[:3] if e.get("text") and e["text"][:200] not in evidence]
    if stop and not fails and t_end - last > 5:
        why.append(f"No further messages for this UE in the last {t_end - last:.0f} s of the capture.")
    outcome = "failed" if (stop or fails) else "complete"
    keep = evs[:MAX_EVENTS_PER_UE]
    ids = {k: v for k, v in u["ids"].items() if k != "rnti"}
    rnti = next((f"0x{v:04x}" for k, v in u["ids"].items() if k == "rnti"), None)
    return {"index": n, "name": f"UE {n}" + (f" (c-rnti {rnti})" if rnti else ""), "ids": ids, "rnti": rnti, "linked_by": "assumed same index" if assumed else "ids", "outcome": outcome,
            "stages": stages, "stopped_before": stop["id"] if stop else None, "why": why, "evidence": evidence[:6], "fail_at": fail_at if outcome == "failed" and fail_at is not None and fail_at < len(keep) else None,
            "t_start": round(t0, 3), "duration_s": round(last - t0, 6), "messages": len(msgs), "events": [_ev_out({**e, "t": e["t"] - 0.0}, t0) for e in keep]}


def format_text(doc: dict) -> str:
    out = []
    s = doc["summary"]
    out.append(f"{s['ues']} UE(s): {s['complete']} complete, {s['failed']} failed. NG Setup {'ok' if doc.get('ng_setup_ok') else 'not seen'}.")
    for f in doc.get("setup_failures", []):
        out.append(f"  SETUP FAILURE {f['message']}: {f['why']}")
    if doc.get("setup"):
        out.append("\nInterface setup and cell-level events:")
        for e in doc["setup"][:40]:
            out.append(f"   +{e['t']:9.4f}s  {e['frm']} -> {e['to']}  {e['layer']} {e['label']}"[:150])
    for u in doc["ues"]:
        out.append(f"\n{u['name']}  ids={u['ids']}  {u['outcome'].upper()}  ({u['messages']} messages over {u['duration_s']:.3f} s)")
        for i, e in enumerate(u["events"]):
            mark = ">>" if u["fail_at"] == i else "  "
            arrow = f"{e['frm']} -> {e['to']}" if e["frm"] != e["to"] else f"{e['frm']} (note)"
            out.append(f"{mark} +{e['t']:9.4f}s  {arrow:<16} {e['layer']} {e['label']}"[:170])
        for w in u["why"]:
            out.append(f"  why: {w}")
        for ev in u["evidence"][:3]:
            out.append(f"       e.g. {ev}")
    return "\n".join(out)
