"""Records the gNB's JSON metrics (remote-control WebSocket) to /out/gnb_metrics.jsonl, one compact report per line.

Runs next to the gNB during the attach test; stops when killed. The file is the real-capture fixture for the live monitor.
"""
import json
import signal
import sys
import time

sys.path.insert(0, "/homelab")
from oran_homelab.wsclient import MetricsFeed  # noqa: E402

out = open("/out/gnb_metrics.jsonl", "w", encoding="utf-8")


def record(text: str) -> None:
    try:
        out.write(json.dumps(json.loads(text), separators=(",", ":")) + "\n")
    except ValueError:
        out.write(json.dumps({"unparsed": text[:500]}) + "\n")
    out.flush()


feed = MetricsFeed("127.0.0.1", 8001, record, retry_s=1.0, on_state=lambda s: print("metrics feed:", s, flush=True))
feed.start()
signal.signal(signal.SIGTERM, lambda *_: (feed.stop(), out.close(), sys.exit(0)))
while True:
    time.sleep(1)
