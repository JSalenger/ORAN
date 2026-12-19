from __future__ import annotations

from dataclasses import dataclass, field, asdict

IMPLEMENTED = "implemented"
TEST_ONLY = "test_only"
PACKED_UNUSED = "packed_unused"
MISSING = "missing"
OUT_OF_SCOPE = "out_of_scope"
STATUSES = (IMPLEMENTED, TEST_ONLY, PACKED_UNUSED, MISSING, OUT_OF_SCOPE)

STATUS_HELP = {
    IMPLEMENTED: "ASN.1/definition exists and hand-written production code references it",
    TEST_ONLY: "only tests reference it",
    PACKED_UNUSED: "the codec/definition exists but no production code references it",
    MISSING: "no codec, no definition, no references",
    OUT_OF_SCOPE: "not a gNB responsibility (for example NAS, which the gNB forwards opaquely)",
}


@dataclass
class Item:
    id: str
    protocol: str
    spec: str
    name: str
    kind: str  # message | sib | ie | mac_ce | nas_message
    status: str
    group: str = ""
    symbol: str = ""  # the C++ type or identifier that was searched for
    src_files: int = 0
    test_files: int = 0
    examples: list[str] = field(default_factory=list)
    note: str = ""

    def to_dict(self) -> dict:
        return asdict(self)
