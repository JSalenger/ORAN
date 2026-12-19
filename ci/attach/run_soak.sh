#!/bin/bash
# Runs inside the `ran` container: several srsUE processes attach, churn and carry traffic through the ZMQ broker
# (tools/soak/oran_soak/zmq_broker.py) against one OCUDU gNB and the Open5GS core. Writes the oran-soak failure register
# to /out/soak-register.json and the per-process logs to /out/soak/.
# Env: SOAK_UES (2 to 4, default 3), SOAK_DURATION (seconds, default 300), SOAK_SEED (default 1).
set -u
UES=${SOAK_UES:-3}; DURATION=${SOAK_DURATION:-300}; SEED=${SOAK_SEED:-1}
OUT=/out; WORK=$OUT/soak
rm -rf "$WORK" "$OUT/soak-register.json"; mkdir -p "$WORK"
export PYTHONDONTWRITEBYTECODE=1
cd /homelab
python3 - <<PY
import sys; sys.path.insert(0, "/homelab")
from oran_homelab.config import load
from oran_homelab.render import render_gnb, render_srsue
cfg = load("/homelab.toml")
g = render_gnb(cfg, zmq=True)
g = g.replace("addrs: 127.0.0.5", "addrs: 10.53.1.2").replace("bind_addrs: 127.0.0.1", "bind_addrs: 10.53.1.1")
# gNB tx binds 2000 and rx connects to the broker on 2001; the broker fans the downlink out to every UE.
old = "tx_port=tcp://127.0.0.1:2000,rx_port=tcp://127.0.0.1:2001"
assert old in g, "gNB ZMQ device_args changed"
g = g.replace(old, "tx_port=tcp://*:2000,rx_port=tcp://localhost:2001")
g = g.replace("filename: /tmp/gnb.log", "filename: stdout")  # the soak harness reads the gNB log from the process output
g = g.replace("/tmp/gnb_", "$OUT/gnb_soak_").replace("all_level: warning", "all_level: info")
open("/tmp/gnb-soak.yml", "w").write(g)
u = render_srsue(cfg)
import re
def sub(pat, rep):
    global u
    u, n = re.subn(pat, rep, u, flags=re.M)
    assert n == 1, pat
sub(r"^device_args = .*$", "device_args = tx_port=tcp://*:{ue_tx_port},rx_port=tcp://localhost:{ue_rx_port},base_srate=23.04e6")
sub(r"^netns = .*$", "netns = ue{ue}")
sub(r"^ip_devname = .*$", "ip_devname = tun_srs{ue}")
sub(r"^imsi = .*$", "imsi = {imsi:015d}")
sub(r"^filename = .*$", "filename = $WORK/ue{ue}.srs.log")
sub(r"^all_level = warning$", "all_level = info")
sub(r"^imei = .*$", "imei = 35349006987331{ue}")
open("/tmp/ue.conf.tpl", "w").write(u)
PY
PL=$(python3 -c "print(','.join(str(x) for x in [0,3,6,9][:$UES]))")

# Start the broker and the gNB here, not in the harness: the gNB sometimes starts without its downlink ever being pulled (its tx
# ring then fills and the radio floods RF overflow warnings), so each start is checked and retried. The harness only reads the logs.
BROKER_ARGS="--ues $UES --pathloss-db $PL --sample-rate 23.04e6 --realtime --stats-every 2"
stop_stack() {
    pkill -INT -x gnb 2>/dev/null; pkill -INT -f zmq_broker.py 2>/dev/null; sleep 3
    pkill -9 -x gnb 2>/dev/null; pkill -9 -f zmq_broker.py 2>/dev/null; sleep 1
}
start_stack() {  # $1 = broker_first | gnb_first
    stop_stack
    mkdir -p "$WORK"; : > "$WORK/broker.log"; : > "$WORK/gnb.log"
    if [ "$1" = broker_first ]; then
        python3 /soak/oran_soak/zmq_broker.py $BROKER_ARGS > "$WORK/broker.log" 2>&1 &
        sleep 1; gnb -c /tmp/gnb-soak.yml > "$WORK/gnb.log" 2>&1 &
    else
        gnb -c /tmp/gnb-soak.yml > "$WORK/gnb.log" 2>&1 &
        for i in $(seq 1 30); do grep -q "gNB started" "$WORK/gnb.log" && break; sleep 1; done
        python3 /soak/oran_soak/zmq_broker.py $BROKER_ARGS > "$WORK/broker.log" 2>&1 &
    fi
    local dl=0
    for i in $(seq 1 25); do
        dl=$(grep "broker: stats" "$WORK/broker.log" | tail -1 | grep -o "'dl_blocks': [0-9]*" | grep -o "[0-9]*$")
        [ "${dl:-0}" -gt 100 ] && break
        sleep 1
    done
    echo "start $1: dl_blocks=${dl:-0} after $i s; $(grep 'broker: stats' "$WORK/broker.log" | tail -1)"
    [ "${dl:-0}" -gt 100 ]
}
UP=false
for attempt in broker_first gnb_first broker_first gnb_first broker_first; do
    if start_stack $attempt; then UP=true; break; fi
    echo "--- downlink did not flow ($attempt); gnb log without overflow lines:"; grep -v overflow "$WORK/gnb.log" | tail -15 | cut -c1-200
done
$UP || echo "the downlink never flowed; the soak will report what it sees"
cat > /tmp/soak.toml <<TOML
backend = "process"
[work]
dir = "$WORK"
[[stack]]
name = "broker"
external = true
[[stack]]
name = "gnb"
external = true
[ue]
cmd = ["srsue", "{conf}"]
conf_template = "/tmp/ue.conf.tpl"
imsi_base = 1010000000001
attach_ok = "PDU Session Establishment successful"
attach_timeout_s = 60
detach_signal = "SIGINT"
detach_timeout_s = 15
[traffic]
cmd = ["ip", "netns", "exec", "ue{ue}", "iperf3", "-c", "10.45.0.1", "-t", "5"]
mbps_regex = "([0-9.]+) Mbits/sec\\\\s+(?:\\\\d+\\\\s+)?sender"
timeout_s = 30
[churn]
min_up_s = 45
max_up_s = 90
min_down_s = 5
max_down_s = 15
ramp_s = 20
stagger_s = 25
TOML
for i in $(seq 0 $((UES - 1))); do ip netns add ue$i 2>/dev/null || true; done
cd /soak
python3 -m oran_soak /tmp/soak.toml --ues "$UES" --duration "$DURATION" --seed "$SEED" --traffic-every 20 --keep-going \
    --json "$OUT/soak-register.json"
rc=$?
echo "oran-soak exit code $rc"
GNB_ALIVE=true; pgrep -x gnb >/dev/null || GNB_ALIVE=false
BROKER_ALIVE=true; pgrep -f zmq_broker.py >/dev/null || BROKER_ALIVE=false
stop_stack
# The harness only reads the gNB and broker logs, so a process that died during the run is recorded here.
python3 - "$OUT/soak-register.json" "$GNB_ALIVE" "$BROKER_ALIVE" <<'PY'
import json, sys
path, gnb, broker = sys.argv[1:4]
d = json.load(open(path))
for name, alive in (("gnb", gnb), ("broker", broker)):
    if alive != "true":
        d["failures"].append({"kind": "crash", "component": name, "t_s": d["soak"]["duration_s"], "detail": f"{name} was not running at the end of the soak", "ue": None, "count": 1})
json.dump(d, open(path, "w"), indent=2)
PY
# Exit 0 whenever a register was written: the workflow decides what counts as a failure.
[ -s "$OUT/soak-register.json" ]
