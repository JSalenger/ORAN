"""Builds OCUDU-style capture files (link type 252, Export PDU) from hand-made PER headers, for the ladder tests."""

import struct


def _len(n: int) -> bytes:
    return bytes([n]) if n < 128 else struct.pack(">H", 0x8000 | n)


def uint_ie(ie_id: int, value: int, bits: int) -> bytes:
    """An id information element whose value is an INTEGER with a PER length field of `bits` bits (2 for 32-bit ids, 3 for AMF)."""
    n = max(1, (value.bit_length() + 7) // 8)
    body = bytes([(n - 1) << (8 - bits)]) + value.to_bytes(n, "big")
    return struct.pack(">H", ie_id) + b"\x00" + _len(len(body)) + body


def raw_ie(ie_id: int, body: bytes = b"\x00") -> bytes:
    return struct.pack(">H", ie_id) + b"\x00" + _len(len(body)) + body


def pdu(choice: int, code: int, ies: list[bytes], shift: int = 5) -> bytes:
    body = b"\x00" + struct.pack(">H", len(ies)) + b"".join(ies)
    return bytes([choice << shift, code, 0x00]) + _len(len(body)) + body


def export_pdu(name: str, payload: bytes) -> bytes:
    nm = name.encode()
    return struct.pack(">HH", 12, len(nm)) + nm + b"\0" * (-len(nm) % 4) + b"\0\0\0\0" + payload


def pcap_file(path: str, records: list[tuple[float, bytes]], dlt: int = 252) -> None:
    with open(path, "wb") as f:
        f.write(struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, dlt))
        for t, data in records:
            f.write(struct.pack("<IIII", int(t), int((t % 1) * 1e6), len(data), len(data)) + data)


def mac_frame(uplink: bool, rnti: int, ueid: int, pdu_bytes: bytes) -> bytes:
    ctx = bytes([1, 0 if uplink else 1, 3]) + b"\x02" + struct.pack(">H", rnti) + b"\x03" + struct.pack(">H", ueid) + b"\x06\x00\x05\x00\x04\x00\x10\x01"
    return ctx + pdu_bytes


# NGAP / F1AP / E1AP ids from OCUDU include/ocudu/asn1/*/common.h
def ngap(choice, code, ran=None, amf=None):
    ies = ([uint_ie(10, amf, 3)] if amf is not None else []) + ([uint_ie(85, ran, 2)] if ran is not None else [])
    return export_pdu("ngap", pdu(choice, code, ies))


def f1ap(choice, code, cu=None, du=None):
    ies = ([uint_ie(40, cu, 2)] if cu is not None else []) + ([uint_ie(41, du, 2)] if du is not None else [])
    return export_pdu("f1ap", pdu(choice, code, ies, shift=6))  # F1AP-PDU has no extension bit


def e1ap(choice, code, cp=None, up=None):
    ies = ([uint_ie(2, cp, 2)] if cp is not None else []) + ([uint_ie(3, up, 2)] if up is not None else [])
    return export_pdu("e1ap", pdu(choice, code, ies))
