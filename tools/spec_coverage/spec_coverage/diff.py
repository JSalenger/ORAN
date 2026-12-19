"""Compare two scan JSON files: what moved between two commits (or two dates)."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from .model import IMPLEMENTED, PACKED_UNUSED, STATUSES, TEST_ONLY

# Ranking used to call a change an improvement or a regression.
RANK = {"missing": 0, PACKED_UNUSED: 1, TEST_ONLY: 2, IMPLEMENTED: 3}


def load(path: Path) -> dict:
    return json.loads(Path(path).read_text())


def diff_scans(old: dict, new: dict) -> dict:
    a = {i["id"]: i for i in old["items"]}
    b = {i["id"]: i for i in new["items"]}
    improved: list[dict] = []
    regressed: list[dict] = []
    other: list[dict] = []
    for id_ in sorted(a.keys() & b.keys()):
        s0, s1 = a[id_]["status"], b[id_]["status"]
        if s0 == s1:
            continue
        row = {"id": id_, "kind": b[id_]["kind"], "protocol": b[id_]["protocol"], "from": s0, "to": s1}
        if s0 in RANK and s1 in RANK:
            (improved if RANK[s1] > RANK[s0] else regressed).append(row)
        else:
            other.append(row)
    added = [b[i] for i in sorted(b.keys() - a.keys())]
    removed = [a[i] for i in sorted(a.keys() - b.keys())]
    counts: dict[str, dict] = {}
    for tag, items in (("old", old["items"]), ("new", new["items"])):
        for i in items:
            key = f"{i['protocol']}/{i['kind']}"
            c = counts.setdefault(key, {"old": Counter(), "new": Counter()})
            c[tag][i["status"]] += 1
    return {
        "old": old.get("source", {}), "new": new.get("source", {}),
        "improved": improved, "regressed": regressed, "other": other,
        "added": [{"id": i["id"], "status": i["status"]} for i in added],
        "removed": [{"id": i["id"], "status": i["status"]} for i in removed],
        "counts": {k: {t: dict(v[t]) for t in ("old", "new")} for k, v in counts.items()},
    }


def _src(s: dict) -> str:
    return f"`{s.get('branch', '?')}` @ `{s.get('commit', '')[:10]}` ({s.get('date', '')[:10]})"


def render_diff(d: dict, max_list: int = 60) -> str:
    L = ["# 5G spec coverage diff", "", f"From {_src(d['old'])} to {_src(d['new'])}.", ""]
    L.append(f"{len(d['improved'])} improved, {len(d['regressed'])} regressed, {len(d['other'])} otherwise changed, "
             f"{len(d['added'])} added, {len(d['removed'])} removed.")
    L.append("")
    L.append("| Area | " + " | ".join(f"{s} (old to new)" for s in (IMPLEMENTED, TEST_ONLY, PACKED_UNUSED, "missing")) + " |")
    L.append("|---|---:|---:|---:|---:|")
    for key, c in sorted(d["counts"].items()):
        cells = []
        for s in (IMPLEMENTED, TEST_ONLY, PACKED_UNUSED, "missing"):
            o, n = c["old"].get(s, 0), c["new"].get(s, 0)
            cells.append(f"{o} to {n}" if o != n else str(n))
        L.append(f"| {key} | " + " | ".join(cells) + " |")
    L.append("")
    for title, rows in (("Improved", d["improved"]), ("Regressed", d["regressed"]), ("Other status changes", d["other"])):
        if rows:
            L.append(f"## {title} ({len(rows)})")
            L.append("")
            for r in rows[:max_list]:
                L.append(f"- `{r['id']}`: {r['from']} -> {r['to']}")
            if len(rows) > max_list:
                L.append(f"- ... {len(rows) - max_list} more")
            L.append("")
    for title, rows in (("Added items", d["added"]), ("Removed items", d["removed"])):
        if rows:
            L.append(f"## {title} ({len(rows)})")
            L.append("")
            for r in rows[:max_list]:
                L.append(f"- `{r['id']}` ({r['status']})")
            if len(rows) > max_list:
                L.append(f"- ... {len(rows) - max_list} more")
            L.append("")
    return "\n".join(L) + "\n"
