"""Dashboard panel for the live gNB view. Plugs into dashboard.make_handler(panels=[...]).

A panel is any object with `handle(path, query) -> (status, body_bytes, content_type) | None`; returning None means
"not mine". Keeping the panel here means dashboard.py only needs to know how to ask its panels.
"""

import json
import os

from .live import Monitor, start_live

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dashboard_static")


# The monitor of the running `dashboard --live`, so the overview plugin (plugins/live_gnb.py) can read it.
ACTIVE: Monitor | None = None


def handle(path: str, query: dict):
    """Routes /live and /api/live; None when live monitoring is not running (so they 404 like any unknown page)."""
    return LivePanel(ACTIVE).handle(path, query) if ACTIVE is not None else None


class LivePanel:
    def __init__(self, monitor: Monitor, tailers=()):
        self.monitor, self.tailers = monitor, list(tailers)

    @classmethod
    def from_files(cls, gnb_log: str | None, metrics_json: str | None, replay: bool = False, metrics_ws: tuple[str, int] | None = None) -> "LivePanel":
        global ACTIVE
        mon, tailers = start_live(gnb_log, metrics_json, replay, metrics_ws=metrics_ws)
        ACTIVE = mon
        return cls(mon, tailers)

    def close(self):
        global ACTIVE
        if ACTIVE is self.monitor:
            ACTIVE = None
        for t in self.tailers:
            t.stop()

    def handle(self, path: str, query: dict):
        if path == "/live":
            with open(os.path.join(STATIC_DIR, "live.html"), "rb") as f:
                return 200, f.read(), "text/html; charset=utf-8"
        if path == "/api/live":
            try:
                since = int(query.get("since", 0))
            except ValueError:
                since = 0
            return 200, json.dumps(self.monitor.snapshot(since)).encode(), "application/json"
        return None
