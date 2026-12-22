#!/bin/bash
# Starts the Open5GS 5GC and provisions the test subscriber. Env: see compose.yml / core.env.
set -e
cd /open5gs
export PYTHONPATH=/open5gs/src
export UE_GATEWAY_IP="${UE_IP_BASE}.1" UE_IP_RANGE="${UE_IP_BASE}.0/24"
export INSTALL_ARCH=x86_64-linux-gnu
[ "$(uname -m)" = aarch64 ] && export INSTALL_ARCH=aarch64-linux-gnu
envsubst < open5gs-5gc.yml.in > open5gs-5gc.yml
# OCUDU's stock core config lists TACs 7, 8 and 9 for its NTN example. The resulting 3-entry TAI list in the
# Registration Accept cannot be decoded by srsUE ("5GS tracking area identity list: Length (19) does not equal
# expected length 7"), so the UE never registers. Keep only TAC 7.
python3 - <<'PY'
import re
t = open("open5gs-5gc.yml").read()
t = re.sub(r"    # TACs 8 and 9[^\n]*\n(    - plmn_id:\n        mcc: \S+\n        mnc: \S+\n      tac: [89]\n)+", "", t)
open("open5gs-5gc.yml", "w").write(t)
PY
grep -c "tac: [89]" open5gs-5gc.yml && echo "ERROR: TACs 8/9 still present" && exit 1 || true
# 127.0.0.0/8 is all local on lo, so the per-NF loopback addresses need no extra interfaces.
until nc -z "$MONGODB_IP" 27017; do echo "waiting for mongodb"; sleep 1; done
python3 setup_tun.py --ip_range "${UE_IP_RANGE}"
# SUBSCRIBER_DB holds one or more subscribers separated by ";" (the soak job attaches several UEs).
IFS=';' read -ra SUBS <<< "${SUBSCRIBER_DB}"
for sub in "${SUBS[@]}"; do
    python3 add_users.py --mongodb "${MONGODB_IP}" --subscriber_data "${sub}"
done
exec stdbuf -oL "$@"
