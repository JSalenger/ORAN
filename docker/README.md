# Docker homelab stack

`compose.yml` ties together three things:

- `tools`: the `oran_homelab` Python tools (image built from this repo) to render the gNB config.
- `5gc`: Open5GS with MongoDB, built from `docker/open5gs` in your checkout of the OCUDU fork.
- `gnb`: the OCUDU gNB, built from the fork's `docker/Dockerfile` with UHD for a USRP B210. `gnb-zmq` is the same
  without USB, for ZMQ with a config you supply via `GNB_CONFIG`.

```sh
export OCUDU_DIR=$PWD/../../ocudu        # your checkout of JSalenger/ocudu
cd docker && cp ../tools/homelab/homelab.example.toml homelab.toml    # edit it
docker compose --profile tools run --rm tools          # writes gnb.yml into the gnb-config volume
docker compose --profile b210 up --build               # core + gNB on a B210
```

## Limits (untested on hardware)

- SoapySDR is optional and experimental: `ENABLE_SOAPY=On docker compose ... build gnb` passes `-DENABLE_SOAPY=On`. It only takes effect once ocudu PR 12 has merged and the fork's `docker/Dockerfile` installs `libsoapysdr-dev` and the runtime library. Untested.
- SIMs: the core image reads subscribers from `SUBSCRIBER_DB` (a CSV, default the fork's example), not from
  `homelab.toml`. Edit that CSV to match your SIMs.
- The gNB image compiles UHD and OCUDU from source: expect a long first build.
- B210 needs USB 3 and `privileged: true`; run `oran_homelab doctor` on the host for radio checks.
- `docs/homelab.md` describes the non-Docker flow.
