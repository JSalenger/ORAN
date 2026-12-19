#!/bin/bash
# Runs inside the `ran` container: gNB + srsUE over ZMQ, waits for the UE to get an IP, then pings through the core.
# Logs are left in /out for the tracer. Exit code 0 means the UE got an IP and the ping worked.
set -u
OUT=/out; mkdir -p "$OUT"; rm -f "$OUT"/*.log
CORE_GW=${CORE_GW:-10.45.0.1}
cd /homelab
python3 -m oran_homelab render -c /homelab.toml >/dev/null 2>&1 || true   # writes out/ under the homelab dir
python3 - <<'PY'
import sys; sys.path.insert(0, "/homelab")
from oran_homelab.config import load
from oran_homelab.render import render_gnb, render_srsue
cfg = load("/homelab.toml")
g = render_gnb(cfg, zmq=True)
# In the container network the AMF is the core container, not loopback.
g = g.replace("addrs: 127.0.0.5", "addrs: 10.53.1.2").replace("bind_addrs: 127.0.0.1", "bind_addrs: 10.53.1.1")
g = g.replace("/tmp/gnb.log", "/out/gnb.log").replace("/tmp/gnb_", "/out/gnb_")  # log and all pcaps (ngap, f1ap, e1ap, mac) go to /out
g = g.replace("all_level: warning", "all_level: info")  # CI wants the detail for debugging
# JSON metrics are served on the remote-control WebSocket; one key (metrics.enable_json) turns the feed on.
g += "\nmetrics:\n  enable_json: true\nremote_control:\n  enabled: true\n  bind_addr: 127.0.0.1\n  port: 8001\n"
open("/tmp/gnb.yml", "w").write(g)
u = render_srsue(cfg).replace("/tmp/ue.log", "/out/ue.log").replace("all_level = warning", "all_level = info")
open("/tmp/ue.conf", "w").write(u)
PY
ip netns add ue1 2>/dev/null || true
gnb -c /tmp/gnb.yml > $OUT/gnb.stdout.log 2>&1 &
GNB=$!
sleep 8
python3 /capture_metrics.py > $OUT/capture_metrics.stdout.log 2>&1 &
CAP=$!
srsue /tmp/ue.conf > $OUT/ue.stdout.log 2>&1 &
UE=$!
rc=1
for i in $(seq 1 ${ATTACH_TIMEOUT:-60}); do
    if ip netns exec ue1 ip -4 addr show tun_srsue 2>/dev/null | grep -q "inet "; then
        sleep 2
        ip netns exec ue1 ping -c 5 -W 2 "$CORE_GW" | tee $OUT/ping.log
        [ "${PIPESTATUS[0]}" -eq 0 ] && rc=0
        break
    fi
    sleep 1
done
ip netns exec ue1 ip addr > $OUT/ue_ip.log 2>&1
kill $UE $GNB 2>/dev/null; sleep 2; kill $CAP 2>/dev/null
exit $rc
