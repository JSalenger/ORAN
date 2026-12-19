"""Markdown report from a scan result."""

from __future__ import annotations

from collections import Counter, defaultdict

from .model import (IMPLEMENTED, MISSING, OUT_OF_SCOPE, PACKED_UNUSED, STATUS_HELP, STATUSES, TEST_ONLY)
from .protocols import PROTOCOLS

TITLES = {k: f"{v['title']} ({v['spec'].replace('3GPP ', '')})" for k, v in PROTOCOLS.items()}
TITLES["mac"] = "MAC control elements (TS 38.321)"
TITLES["nas"] = "NAS 5GMM/5GSM (TS 24.501)"
ORDER = ["rrc", "ngap", "f1ap", "e1ap", "xnap", "nrppa", "mac", "nas"]
ICON = {IMPLEMENTED: "✅", TEST_ONLY: "🧪", PACKED_UNUSED: "📦", MISSING: "❌", OUT_OF_SCOPE: "➖"}


def _pct(n: int, d: int) -> str:
    return f"{100 * n / d:.0f}%" if d else "-"


def summary(items: list[dict]) -> dict:
    out: dict = {}
    for proto in ORDER:
        for kind in sorted({i["kind"] for i in items if i["protocol"] == proto}):
            sel = [i for i in items if i["protocol"] == proto and i["kind"] == kind]
            c = Counter(i["status"] for i in sel)
            out[f"{proto}/{kind}"] = {"total": len(sel), **{s: c.get(s, 0) for s in STATUSES}}
    return out


def render(scan: dict, cross: list[dict] | None, max_list: int = 40) -> str:
    items = scan["items"]
    src = scan["source"]
    L: list[str] = []
    L.append("# 5G spec coverage report")
    L.append("")
    L.append(f"Scanned: `{src.get('branch', '?')}` @ `{src.get('commit', '')[:10]}` ({src.get('date', '')[:10]}) - {src.get('subject', '')}  ")
    L.append(f"Files read: {scan['files_scanned']['src']} production, {scan['files_scanned']['tests']} test.")
    L.append("")
    L.append("**How to read this.** The generated ASN.1 codec is treated as the spec's message list. A message or field is *implemented* "
             "when hand-written production code references it, *packed-but-unused* when only the codec has it, and *missing* when "
             "not even the codec does. This is a name-based heuristic over source text: it shows where to look, it does not prove "
             "a feature works on air. Bench testing is the only proof.")
    L.append("")
    L.append("| Status | Meaning |\n|---|---|")
    for s in STATUSES:
        L.append(f"| {ICON[s]} `{s}` | {STATUS_HELP[s]} |")
    L.append("")

    L.append("## Summary")
    L.append("")
    L.append("| Area | Items | " + " | ".join(f"{ICON[s]} {s}" for s in STATUSES) + " | Implemented % |")
    L.append("|---|---:|" + "---:|" * len(STATUSES) + "---:|")
    for key, row in summary(items).items():
        proto, kind = key.split("/")
        scoped = row["total"] - row[OUT_OF_SCOPE]
        L.append(f"| {TITLES[proto]} - {kind} | {row['total']} | " + " | ".join(str(row[s]) for s in STATUSES)
                 + f" | {_pct(row[IMPLEMENTED], scoped)} |")
    L.append("")

    if cross:
        L.append("## Cross-check against the hand-written gap spec")
        L.append("")
        c = Counter(x["verdict"] for x in cross)
        L.append(f"{c.get('agree', 0)} agree, {c.get('disagree', 0)} disagree, {c.get('inconclusive', 0)} inconclusive, "
                 f"{c.get('not_scanned', 0) + c.get('unmapped', 0)} not scannable.")
        L.append("")
        L.append("| Need | Recorded | Scanner | Verdict |\n|---|---|---|---|")
        for x in cross:
            L.append(f"| {x['need']} | {x['seed_status']} | {', '.join(x['scanned']) or '-'} | {x['verdict']} |")
        L.append("")

    L.append("## Gaps to work on")
    L.append("")
    for proto in ORDER:
        for kind in ("message", "sib", "mac_ce"):
            sel = [i for i in items if i["protocol"] == proto and i["kind"] == kind and i["status"] in (PACKED_UNUSED, MISSING, TEST_ONLY)]
            if not sel:
                continue
            L.append(f"### {TITLES[proto]}{' - SIBs' if kind == 'sib' else ''}")
            L.append("")
            for i in sel[:max_list * 3]:
                extra = f" ({i['note']})" if i["note"] else ""
                L.append(f"- {ICON[i['status']]} `{i['group']}` **{i['name']}**{extra}")
            L.append("")

    ie = [i for i in items if i["kind"] == "ie"]
    if ie:
        L += _ie_sections(items, max_list)
    return "\n".join(L) + "\n"


def _ie_sections(items: list[dict], max_list: int) -> list[str]:
    L: list[str] = []
    L.append("## IE-level coverage")
    L.append("")
    L.append("Walks the fields (RRC structs) or protocol IEs (NGAP, F1AP, E1AP, XnAP, NRPPa message containers) and checks whether "
             "production code mentions them. For the non-RRC protocols an IE counts only when the file that mentions it also names the "
             "message (a `weak` match, name found only elsewhere in the protocol, is counted but marked in the JSON). "
             "Common names can still give false positives, so treat 'referenced' as an upper bound and the unreferenced lists as reliable.")
    L.append("")
    for proto in ORDER:
        rows_p = [i for i in items if i["protocol"] == proto and i["kind"] == "ie"]
        if not rows_p:
            continue
        by_root: dict[str, list[dict]] = defaultdict(list)
        for i in rows_p:
            by_root[i["group"]].append(i)
        L.append(f"### {TITLES[proto]}")
        L.append("")
        used_all = sum(1 for r in rows_p if r["status"] in (IMPLEMENTED, TEST_ONLY))
        L.append(f"{len(rows_p)} IEs, {used_all} referenced ({_pct(used_all, len(rows_p))}).")
        L.append("")
        if proto == "rrc":
            L.append("| Struct | Fields | Referenced | Unreferenced | Referenced % |\n|---|---:|---:|---:|---:|")
            for root, rows in sorted(by_root.items(), key=lambda kv: -len(kv[1])):
                used = sum(1 for r in rows if r["status"] in (IMPLEMENTED, TEST_ONLY))
                L.append(f"| `{root}` | {len(rows)} | {used} | {len(rows) - used} | {_pct(used, len(rows))} |")
            L.append("")
            for root in ("sib1_s", "mib_s"):
                rows = [r for r in by_root.get(root, []) if r["status"] == PACKED_UNUSED]
                if rows:
                    L.append(f"<details><summary>Unreferenced fields of <code>{root}</code> ({len(rows)})</summary>\n")
                    for r in rows[:max_list * 5]:
                        L.append(f"- `{r['name']}`")
                    L.append("\n</details>\n")
            continue
        # Messages the code handles but whose optional top-level IEs it never touches.
        gaps = []
        for root, rows in by_root.items():
            top = [r for r in rows if r["name"].count(".") == 1]
            if not any(r["status"] in (IMPLEMENTED, TEST_ONLY) for r in top):
                continue
            miss = [r["name"].split(".")[-1] for r in top if r["status"] == PACKED_UNUSED]
            if miss:
                gaps.append((root, len(top), miss))
        gaps.sort(key=lambda g: (-len(g[2]), g[0]))
        L.append(f"Messages in use whose top-level IEs are never referenced ({len(gaps)} messages, largest first):")
        L.append("")
        L.append("| Message | IEs | Unreferenced IEs |\n|---|---:|---|")
        for root, n, miss in gaps[:max_list]:
            more = f", +{len(miss) - 8} more" if len(miss) > 8 else ""
            L.append(f"| `{root}` | {n} | {', '.join(f'`{m}`' for m in miss[:8])}{more} |")
        L.append("")
    return L
