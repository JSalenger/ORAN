"""Panel for `oran-homelab ladder --json`: per-UE attach ladder, with the stage and cause where an attach failed."""

from urllib.parse import quote

from oran_homelab.panels import FAIL, INFO, OK, UNKNOWN, Panel, Status


class AttachLadder(Panel):
    id, title, area = "attach-ladder", "Attach ladder (pcap)", "ues"
    order = 20
    description = "Message sequence of each UE's attach from the gNB pcaps and logs, with the failing stage marked."
    stale_after_hours = 72

    def accepts(self, doc):
        return isinstance(doc, dict) and doc.get("kind") == "attach_ladder" and isinstance(doc.get("ues"), list)

    def status(self, runs):
        if not runs:
            return Status(UNKNOWN, "No pcap analysed yet.",
                          hint="Enable the pcap section of the gNB config, then run `oran-homelab ladder --pcap /tmp/gnb_ngap.pcap --json runs/ladder.json`.")
        s = runs[-1].doc.get("summary") or {}
        n, bad = s.get("ues", 0), s.get("failed", 0)
        if not n and not bad:
            return Status(INFO, "No UE seen in the capture.", hint="Attach a phone while the pcaps are enabled.")
        first = next((u for u in runs[-1].doc["ues"] if u.get("outcome") == "failed"), None)
        why = (first["why"][0] if first and first.get("why") else "") or "; ".join(f["why"] for f in runs[-1].doc.get("setup_failures", []))
        metrics = [{"label": "UEs", "value": n, "unit": ""}, {"label": "Complete", "value": s.get("complete", 0), "unit": ""}, {"label": "Failed", "value": bad, "unit": ""}]
        if bad:
            return Status(FAIL, f"{bad} of {n} attach(es) failed. {why}"[:300], metrics, "Open the ladder and read the marked row.")
        return Status(OK, f"{n} UE(s) attached and got a PDU session.", metrics)

    def view(self, runs):
        if not runs:
            return [{"type": "text", "text": "No ladder document yet."}]
        run = runs[-1]
        doc = run.doc
        out = [{"type": "kv", "title": "Newest run", "items": [["file", run.id], ["time", run.time], ["NG Setup", "ok" if doc.get("ng_setup_ok") else "not seen"]]}]
        rows = [[u["name"], {"text": u["outcome"], "level": OK if u["outcome"] == "complete" else FAIL}, u.get("messages", 0),
                 (u.get("why") or [""])[0][:160]] for u in doc["ues"]]
        out.append({"type": "table", "title": "UEs", "columns": ["UE", "Outcome", "Messages", "Why"], "rows": rows})
        for u in doc["ues"]:
            out.append({"type": "image", "title": u["name"], "src": f"/api/ladder.svg?id={quote(run.id)}&ue={u['index']}", "alt": f"Message ladder for {u['name']}"})
        return out


PANELS = [AttachLadder()]
