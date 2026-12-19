#!/bin/bash
# Starts the Open5GS 5GC and provisions the test subscriber. Env: see compose.yml / core.env.
set -e
cd /open5gs
export PYTHONPATH=/open5gs/src
export UE_GATEWAY_IP="${UE_IP_BASE}.1" UE_IP_RANGE="${UE_IP_BASE}.0/24"
export INSTALL_ARCH=x86_64-linux-gnu
[ "$(uname -m)" = aarch64 ] && export INSTALL_ARCH=aarch64-linux-gnu
envsubst < open5gs-5gc.yml.in > open5gs-5gc.yml
# 127.0.0.0/8 is all local on lo, so the per-NF loopback addresses need no extra interfaces.
until nc -z "$MONGODB_IP" 27017; do echo "waiting for mongodb"; sleep 1; done
python3 setup_tun.py --ip_range "${UE_IP_RANGE}"
python3 add_users.py --mongodb "${MONGODB_IP}" --subscriber_data "${SUBSCRIBER_DB}"
exec stdbuf -oL "$@"
