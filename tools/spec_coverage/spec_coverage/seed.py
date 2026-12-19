"""Cross-check scanner output against hand-recorded findings."""

from __future__ import annotations

import json
from pathlib import Path

from .model import IMPLEMENTED, MISSING, PACKED_UNUSED, TEST_ONLY

# What scanner statuses are consistent with each recorded status.
EXPECTED = {
    "implemented": {IMPLEMENTED},
    "missing": {MISSING, PACKED_UNUSED, TEST_ONLY},
}


def cross_check(seed_path: Path, items: list[dict]) -> list[dict]:
    seed = json.loads(Path(seed_path).read_text())
    by_id = {i["id"]: i for i in items}
    out = []
    for e in seed["entries"]:
        found = [by_id[s] for s in e["scan_ids"] if s in by_id]
        scanned = [f["status"] for f in found]
        if e["scan_ids"] and len(found) != len(e["scan_ids"]):
            verdict = "unmapped"  # an id in the seed no longer exists in the scan
        elif not found:
            verdict = "not_scanned"
        elif e["seed_status"] in EXPECTED:
            ok = all(s in EXPECTED[e["seed_status"]] for s in scanned)
            verdict = "agree" if ok else "disagree"
        else:
            verdict = "inconclusive"
        out.append({**e, "scanned": scanned, "verdict": verdict})
    return out
