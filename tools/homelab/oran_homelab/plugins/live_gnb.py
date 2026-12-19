"""Overview panel for the live gNB monitor (`oran-homelab dashboard --live`). The streaming page is at /live."""

from datetime import datetime, timezone

from oran_homelab import live_panel
from oran_homelab.panels import FAIL, INFO, OK, UNKNOWN, WARN, Panel, Run, Status


def _rate(bps):
    return f"{bps / 1e6:.2f} Mbit/s" if bps >= 1e6 else f"{bps / 1e3:.1f} kbit/s"


class LiveGnb(Panel):
    id, title, area, order = "live-gnb", "Live gNB", "ues", 10
    description = "Attached UEs, signal quality, throughput and alerts from the running gNB. Streaming view: /live."

    def collect(self, ctx):
        mon = live_panel.ACTIVE
        if mon is None:
            return []
        snap = mon.snapshot()
        return [Run(id="live", time=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), doc=snap)]

    def status(self, runs):
        if not runs:
            return Status(UNKNOWN, "Live monitoring is off.", hint="Start the dashboard with `--live --gnb-log <gnb log> --metrics-json <metrics file>`.")
        d = runs[-1].doc
        active = [a for a in d["alerts"] if a["active"]]
        bad = [a for a in active if a["severity"] == "bad"]
        metrics = [{"label": "UEs with data", "value": d["totals"]["connected"], "unit": ""}, {"label": "Downlink", "value": _rate(d["totals"]["dl_brate"]), "unit": ""},
                   {"label": "Uplink", "value": _rate(d["totals"]["ul_brate"]), "unit": ""}, {"label": "Active alerts", "value": len(active), "unit": ""}]
        if d["gnb"]["ng_setup"] is False or bad:
            first = bad[0]["title"] if bad else "AMF link is down"
            return Status(FAIL, f"{len(bad)} serious alert(s): {first}", metrics, "Open /live for the details and run `oran-homelab trace`.")
        if active:
            return Status(WARN, f"{len(active)} alert(s): {active[0]['title']}", metrics, "Open /live for the details.")
        if d["gnb"]["log_lines"] == 0 and d["gnb"]["metrics_reports"] == 0:
            return Status(UNKNOWN, "Waiting for the gNB log or metrics.", metrics, "Start the gNB, or check the paths given to --gnb-log and --metrics-json.")
        if not d["ues"]:
            return Status(INFO, "gNB is running, no UE yet.", metrics)
        return Status(OK, f"{d['totals']['connected']} UE(s) with data, no alerts", metrics)

    def view(self, runs):
        if not runs:
            return [{"type": "text", "text": "Start `oran-homelab dashboard --live` to see UEs and alerts here."}]
        d = runs[-1].doc
        fmt = lambda v: "-" if v is None else v  # noqa: E731
        ues = [[u["ue"], u["state"], fmt(u["metrics"] and u["metrics"]["snr"]), fmt(u["metrics"] and u["metrics"]["rsrp"]), fmt(u["metrics"] and u["metrics"]["dl_bler"]),
                fmt(u["metrics"] and u["metrics"]["ul_bler"]), _rate((u["metrics"] or {}).get("dl_brate", 0)), _rate((u["metrics"] or {}).get("ul_brate", 0))] for u in d["ues"]]
        alerts = [[{"text": a["severity"], "level": "fail" if a["severity"] == "bad" else "warn"}, a["title"], a["detail"], a["count"]] for a in d["alerts"] if a["active"]]
        return [{"type": "text", "text": "Streaming view with history and the event feed: /live"},
                {"type": "table", "title": "UEs", "columns": ["UE", "State", "SNR dB", "RSRP dB", "DL BLER %", "UL BLER %", "DL", "UL"], "rows": ues},
                {"type": "table", "title": "Active alerts", "columns": ["Severity", "What", "Detail", "Seen"], "rows": alerts},
                {"type": "list", "title": "Latest events", "items": [f"{e['ts'][11:23]} {e['text']}" for e in d["events"][-15:]]}]


PANELS = [LiveGnb()]
