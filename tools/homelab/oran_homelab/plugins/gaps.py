"""Spec gaps panel: what the gNB is missing, ranked by how much it matters, with trend and issue links.

Reads the newest spec coverage scan, docs/revisit.md, and the newest failure register and doctor run in the data
folder (see oran_homelab/gaps.py). Items link to a GitHub issue when `gap-issues.json` has one, else to a prefilled
"new issue" page. Table cells with an `href` are links.
"""

import os
from datetime import datetime, timezone

from oran_homelab import gaps
from oran_homelab.panels import INFO, UNKNOWN, WARN, Context, Panel, Run, Status

TOP_PER_TIER = 12
LEVEL = {"blocker": "fail", "homelab": "warn", "lab": "info", "later": "info", "niche": "info"}


class GapsPanel(Panel):
    id, title, area = "spec-gaps", "Missing features", "spec"
    order = 10
    description = "Everything the gNB is missing, ranked by how much it matters for a homelab or a lab customer."

    def accepts(self, doc) -> bool:
        return isinstance(doc, dict) and isinstance(doc.get("items"), list) and isinstance(doc.get("source"), dict)

    def collect(self, ctx: Context) -> list[Run]:
        # One synthetic run: the merged gap model plus the trend, built from the whole data folder.
        revisit = os.environ.get("ORAN_REVISIT") or None
        if not ctx.runs and not os.path.isfile(revisit or gaps.DEFAULT_REVISIT):
            return []
        model = gaps.build(ctx.root, revisit, os.environ.get("ORAN_REPO", gaps.DEFAULT_REPO))
        t = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        scan = model["sources"]["scan"]
        return [Run("gaps", scan["time"] if scan else t, {"model": model, "trend": gaps.trend(ctx.root), "history": gaps.history(ctx.root)})]

    def status(self, runs: list[Run]) -> Status:
        if not runs:
            return Status(UNKNOWN, "No spec scan yet.", hint="Run `python -m spec_coverage scan <ocudu checkout> --json runs/ocudu.json`, then reload.")
        m = runs[-1].doc["model"]
        tc = {k: v["items"] for k, v in m["tier_counts"].items()}
        metrics = [{"label": t["id"], "value": tc[t["id"]], "unit": "items"} for t in m["tiers"]]
        if not m["sources"]["scan"]:
            return Status(UNKNOWN, "Only revisit.md and run data so far: no spec scan in the runs folder.", metrics,
                          "Run `python -m spec_coverage scan <ocudu checkout> --json runs/ocudu.json`.")
        summary = f"{tc['blocker']} blocking, {tc['homelab']} for homelab, {tc['lab']} for labs, {tc['later'] + tc['niche']} later or niche"
        return Status(WARN if tc["blocker"] else INFO, summary, metrics, "Open `oran-homelab gaps` or the Missing features page; blockers come first." if tc["blocker"] else "")

    def view(self, runs: list[Run]) -> list[dict]:
        if not runs:
            return [{"type": "text", "text": "No data yet. Run a spec scan and save its JSON in the runs folder."}]
        d = runs[-1].doc
        m, pts = d["model"], d["trend"]
        w: list[dict] = [{"type": "stat", "label": t["id"], "value": m["tier_counts"][t["id"]]["items"], "unit": "items", "level": LEVEL[t["id"]]} for t in m["tiers"]]
        w.append({"type": "text", "text": "Tiers: " + "; ".join(f"{t['id']} = {t['title'].lower()}" for t in m["tiers"]) + ". Edit oran_homelab/catalog/gap_rules.json to change the ranking."})
        for t in m["tiers"][:3]:
            its = [i for i in m["items"] if i["tier"] == t["id"]]
            if not its:
                continue
            rows = [[i["protocol"], i["title"] + (f" ({i['size']} fields)" if i["kind"] == "ie" else ""), i.get("why", ""),
                     {"text": "issue" if i["issue"]["state"] == "linked" else "open an issue", "href": i["issue"]["url"], "level": "ok" if i["issue"]["state"] == "linked" else "info"}]
                    for i in its[:TOP_PER_TIER]]
            more = f" (top {TOP_PER_TIER} of {len(its)})" if len(its) > TOP_PER_TIER else ""
            w.append({"type": "table", "title": f"{t['title']}{more}", "columns": ["Area", "Gap", "Why it matters", "Issue"], "rows": rows})
        if len(pts) >= 1:
            last, prev = pts[-1], pts[-2] if len(pts) > 1 else None
            protos = sorted({p for pt in pts for p in pt["protocols"]})
            rows = [[p, last["protocols"].get(p, 0), (last["protocols"].get(p, 0) - prev["protocols"].get(p, 0)) if prev else "-"] for p in protos]
            w.append({"type": "table", "title": "Open gap items by protocol (change since the previous scan)", "columns": ["Protocol", "Open", "Change"], "rows": rows})
        for tier in ("blocker", "homelab", "lab"):
            if len(pts) > 1:
                w.append({"type": "series", "title": f"Open '{tier}' gap items per scan", "unit": "items", "points": [{"t": p["time"], "v": p["tiers"][tier]} for p in pts]})
        if len(pts) > 1:
            w.append({"type": "series", "title": "RRC/NGAP/F1AP message implemented per scan", "unit": "%",
                      "points": [{"t": p["time"], "v": p["message_implemented_pct"]} for p in pts if p["message_implemented_pct"] is not None]})
        src = m["sources"]
        w.append({"type": "kv", "title": "Built from", "items": [[k, "none yet" if not v else (v.get("id") or v.get("path"))] for k, v in src.items()]})
        return w


PANELS = [GapsPanel()]
