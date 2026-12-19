"""Redaction for support archives: strips subscriber identities, secrets and network addresses.

Replacements are stable inside one Redactor (the same IMSI is always `IMSI-1`, the same address `IP-3`), so a
support engineer can still follow one subscriber or one peer through a log without learning the real value.
Over-redacting is preferred to leaking: any 15-digit number is treated as an IMSI/IMEI, and any 32 or 64 digit
hex string as a key.
"""

import re
from collections import Counter

# `key = value` style secrets in TOML, YAML, JSON and log lines.
SECRET_KV = re.compile(
    r"(?i)(\b(?:key|ki|opc?|kasme|kausf|kamf|kseaf|knas\w*|krrc\w*|kupenc|secret|password|passwd|token|api[_-]?key|adm1?|pin|serial)\b"
    r"[\"']?\s*[:=]\s*[\"']?)([^\s\"',;}\]]+)")
HEX_KEY = re.compile(r"(?<![0-9A-Fa-f])(?:[0-9A-Fa-f]{64}|[0-9A-Fa-f]{32})(?![0-9A-Fa-f])")
# SUPI/SUCI/IMSI with an explicit label (any digit count 5-16), then bare 15 and 16 digit numbers (IMSI, IMEI, IMEISV).
LABELLED_ID = re.compile(r"(?i)\b(imsi|supi|imei|imeisv|suci)([-:= _]*(?:\w+-)?)(\d{5,16})\b")
BARE_ID = re.compile(r"(?<![\d.])\d{15,16}(?![\d.])")
IPV4 = re.compile(r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.]*\d)")
# IPv6 needs `::` or all eight groups, so times (12:34:56) and MAC addresses are not mistaken for it.
IPV6 = re.compile(
    r"(?<![0-9A-Fa-f:])(?:(?:[0-9A-Fa-f]{1,4}:){7}[0-9A-Fa-f]{1,4}"
    r"|(?:[0-9A-Fa-f]{1,4}:){1,7}:(?:[0-9A-Fa-f]{1,4}(?::[0-9A-Fa-f]{1,4}){0,6})?"
    r"|::(?:[0-9A-Fa-f]{1,4}(?::[0-9A-Fa-f]{1,4}){0,6}))(?![0-9A-Fa-f:])")
MAC = re.compile(r"(?<![0-9A-Fa-f:])(?:[0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}(?![0-9A-Fa-f:])")
KEEP_IPS = {"127.0.0.1", "0.0.0.0", "::1", "::"}


class Redactor:
    def __init__(self, literals=()):
        self.maps: dict[str, dict[str, str]] = {"imsi": {}, "ip": {}, "mac": {}}
        self.counts: Counter = Counter()
        # Exact values known to be secret (from homelab.toml), longest first so a prefix cannot shadow a longer one.
        self.literals = sorted({x for x in literals if isinstance(x, str) and len(x) >= 6}, key=len, reverse=True)

    def _alias(self, group: str, label: str, value: str) -> str:
        m = self.maps[group]
        if value not in m:
            m[value] = f"{label}-{len(m) + 1}"
        self.counts[group] += 1
        return m[value]

    def text(self, s: str) -> str:
        for lit in self.literals:
            if lit in s:
                self.counts["config_secret"] += s.count(lit)
                s = s.replace(lit, "<REDACTED>")
        s = SECRET_KV.sub(self._kv, s)
        s = HEX_KEY.sub(lambda m: self._count("key", "<KEY>"), s)
        s = LABELLED_ID.sub(lambda m: f"{m.group(1)}{m.group(2)}{self._alias('imsi', 'IMSI', m.group(3))}", s)
        s = BARE_ID.sub(lambda m: self._alias("imsi", "IMSI", m.group(0)), s)
        s = IPV6.sub(lambda m: m.group(0) if m.group(0) in KEEP_IPS else self._alias("ip", "IP", m.group(0)), s)
        s = IPV4.sub(lambda m: m.group(0) if m.group(0) in KEEP_IPS else self._alias("ip", "IP", m.group(0)), s)
        s = MAC.sub(lambda m: self._alias("mac", "MAC", m.group(0).lower()), s)
        return s

    def _count(self, group: str, repl: str) -> str:
        self.counts[group] += 1
        return repl

    def _kv(self, m) -> str:
        value = m.group(2)
        if value in ("<KEY>", "<REDACTED>") or value.startswith("IMSI-"):
            return m.group(0)
        self.counts["secret"] += 1
        return m.group(1) + "<REDACTED>"

    def data(self, obj):
        """Redacts every string value in parsed JSON. Keys are left alone (they are schema, not data)."""
        if isinstance(obj, str):
            return self.text(obj)
        if isinstance(obj, list):
            return [self.data(x) for x in obj]
        if isinstance(obj, dict):
            return {k: self.data(v) for k, v in obj.items()}
        return obj
