"""Minimal pcap / pcapng reader for the captures OCUDU writes. Standard library only.

OCUDU writes classic pcap files with link type 252 (Wireshark "Export PDU"): every record is a list of
tag/length options (the dissector name, e.g. "ngap", "f1ap", "e1ap", "mac-nr-framed" or "udp") followed by the
bare protocol PDU. There are no IP or SCTP headers, so a capture holds no direction or addresses. This reader
also accepts ordinary captures (Ethernet, Linux cooked, raw IP, loopback) with SCTP carrying NGAP/F1AP/E1AP, so
a `tcpdump -i any sctp` capture of a real N2 link works too. In those the direction comes from the ports.
"""

import struct
from dataclasses import dataclass, field

DLT_NULL, DLT_EN10MB, DLT_RAW, DLT_LINUX_SLL, DLT_LINUX_SLL2, DLT_EXPORT_PDU = 0, 1, 101, 113, 276, 252
SCTP_PPID = {60: "ngap", 62: "f1ap", 64: "e1ap", 61: "xnap"}  # IANA payload protocol identifiers
SCTP_PORT = {38412: "ngap", 38472: "f1ap", 38462: "e1ap"}
MAX_RECORD = 1 << 24


@dataclass
class Packet:
    t: float                 # seconds since the epoch
    proto: str               # "ngap", "f1ap", "e1ap", "mac-nr", ... (lower case)
    payload: bytes           # the bare PDU (for mac-nr: the framed context + MAC PDU)
    src: str = ""            # only for captures that carry IP/SCTP
    dst: str = ""
    meta: dict = field(default_factory=dict)


class PcapError(ValueError):
    pass


def _export_pdu(data: bytes) -> tuple[str, bytes] | None:
    """Splits an Export PDU record into (dissector name, payload)."""
    i, name = 0, ""
    while i + 4 <= len(data):
        tag, length = struct.unpack_from(">HH", data, i)
        i += 4
        if tag == 0:
            return name.lower(), data[i:]
        if i + length > len(data):
            return None
        if tag == 12:  # EXP_PDU_TAG_DISSECTOR_NAME
            name = data[i:i + length].rstrip(b"\0").decode("ascii", "replace")
        i += (length + 3) & ~3
    return None


def _sctp_chunks(sctp: bytes, src: str, dst: str, t: float):
    """Yields a Packet for every SCTP DATA chunk with a known PPID (fragments are not reassembled)."""
    if len(sctp) < 12:
        return
    sport, dport = struct.unpack_from(">HH", sctp, 0)
    i = 12
    while i + 4 <= len(sctp):
        ctype, flags, length = struct.unpack_from(">BBH", sctp, i)
        if length < 4:
            return
        if ctype == 0 and length > 16 and i + length <= len(sctp):  # DATA
            ppid = struct.unpack_from(">I", sctp, i + 12)[0]
            proto = SCTP_PPID.get(ppid) or SCTP_PORT.get(sport) or SCTP_PORT.get(dport)
            if proto and flags & 0x03 == 0x03:  # B and E bits: an unfragmented message
                yield Packet(t, proto, sctp[i + 16:i + length], f"{src}:{sport}", f"{dst}:{dport}",
                             {"server_port": next((p for p in (sport, dport) if p in SCTP_PORT), None), "to_server": dport in SCTP_PORT})
        i += (length + 3) & ~3


def _ip(data: bytes, t: float):
    if not data:
        return
    ver = data[0] >> 4
    if ver == 4 and len(data) >= 20:
        ihl, proto = (data[0] & 15) * 4, data[9]
        src, dst = ".".join(map(str, data[12:16])), ".".join(map(str, data[16:20]))
        body = data[ihl:struct.unpack_from(">H", data, 2)[0]] if ihl <= len(data) else b""
    elif ver == 6 and len(data) >= 40:
        proto, src, dst, body = data[6], data[8:24].hex(), data[24:40].hex(), data[40:]
    else:
        return
    if proto == 132:
        yield from _sctp_chunks(body, src, dst, t)


def _link(dlt: int, data: bytes, t: float):
    if dlt == DLT_EXPORT_PDU:
        got = _export_pdu(data)
        if got:
            proto, payload = got
            if proto == "udp" and len(payload) > 8 + 6 and payload[8:14] == b"mac-nr":  # OCUDU `mac_type: udp`
                proto, payload = "mac-nr", payload[14:]
            elif proto in ("mac-nr-framed", "mac-nr"):
                proto = "mac-nr"
            yield Packet(t, proto, payload)
    elif dlt == DLT_EN10MB:
        et, off = struct.unpack_from(">H", data, 12)[0] if len(data) >= 14 else 0, 14
        while et in (0x8100, 0x88A8) and len(data) >= off + 4:  # VLAN tags
            et, off = struct.unpack_from(">H", data, off + 2)[0], off + 4
        if et in (0x0800, 0x86DD):
            yield from _ip(data[off:], t)
    elif dlt == DLT_LINUX_SLL and len(data) >= 16:
        yield from _ip(data[16:], t)
    elif dlt == DLT_LINUX_SLL2 and len(data) >= 20:
        yield from _ip(data[20:], t)
    elif dlt == DLT_RAW:
        yield from _ip(data, t)
    elif dlt == DLT_NULL and len(data) >= 4:
        yield from _ip(data[4:], t)


def _read_pcap(buf: bytes):
    magic = buf[:4]
    if magic in (b"\xd4\xc3\xb2\xa1", b"\x4d\x3c\xb2\xa1"):
        end = "<"
    elif magic in (b"\xa1\xb2\xc3\xd4", b"\xa1\xb2\x3c\x4d"):
        end = ">"
    else:
        raise PcapError("not a pcap file")
    nano = magic in (b"\x4d\x3c\xb2\xa1", b"\xa1\xb2\x3c\x4d")
    if len(buf) < 24:
        raise PcapError("truncated pcap header")
    dlt = struct.unpack_from(end + "I", buf, 20)[0]
    i = 24
    while i + 16 <= len(buf):
        sec, frac, incl, _orig = struct.unpack_from(end + "IIII", buf, i)
        i += 16
        if incl > MAX_RECORD or i + incl > len(buf):
            return  # a capture cut short by a crash still yields what was written
        yield sec + frac / (1e9 if nano else 1e6), dlt, buf[i:i + incl]
        i += incl


def _read_pcapng(buf: bytes):
    end, i = "<", 0
    ifaces: list[tuple[int, float]] = []
    while i + 12 <= len(buf):
        btype = struct.unpack_from("<I", buf, i)[0]
        if btype == 0x0A0D0D0A:  # section header: the byte-order magic decides the endianness
            end = "<" if buf[i + 8:i + 12] == b"\x4d\x3c\x2b\x1a" else ">"
            ifaces = []
        btype, blen = struct.unpack_from(end + "II", buf, i)
        if blen < 12 or i + blen > len(buf):
            return
        body = buf[i + 8:i + blen - 4]
        if btype == 1 and len(body) >= 8:  # interface description
            dlt = struct.unpack_from(end + "H", body, 0)[0]
            tsres = 1e6
            j = 8
            while j + 4 <= len(body):
                code, olen = struct.unpack_from(end + "HH", body, j)
                if code == 0:
                    break
                if code == 9 and olen == 1:
                    v = body[j + 4]
                    tsres = 2.0 ** (v & 0x7F) if v & 0x80 else 10.0 ** (v & 0x7F)
                j += 4 + ((olen + 3) & ~3)
            ifaces.append((dlt, tsres))
        elif btype == 6 and len(body) >= 20:  # enhanced packet block
            ifid, hi, lo, cap, _orig = struct.unpack_from(end + "IIIII", body, 0)
            if ifid < len(ifaces) and 20 + cap <= len(body):
                dlt, res = ifaces[ifid]
                yield ((hi << 32) | lo) / res, dlt, body[20:20 + cap]
        i += blen


def read_packets(path: str) -> list[Packet]:
    """All recognised PDUs of one capture file, in file order."""
    with open(path, "rb") as f:
        buf = f.read()
    gen =_read_pcapng(buf) if buf[:4] == b"\x0a\x0d\x0d\x0a" else _read_pcap(buf)
    out: list[Packet] = []
    for t, dlt, data in gen:
        out.extend(_link(dlt, data, t))
    return out
