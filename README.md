# ORAN

Open source 5G software: an O-RAN aligned gNB split into a **Central Unit (CU)** and a **Distributed Unit (DU)**.

> Status: early. This repo holds specs, tooling and diagnostics. The gNB code itself is a fork of OCUDU, see [two-repo layout](docs/repo-layout.md).

## Goals

- Reliable 3GPP spec coverage in an open source 5G gNB (CU/DU split per TS 38.401, F1 interface), with the gaps tracked in the open.
- Easy setup so people can run 5G in a homelab: plug in an SDR such as a USRP B210, run one command, attach a phone.
- Diagnostics that show what is missing and where the RAN fails, which later double as the test oracle for automated work.
- Long term: a supportable private 5G RAN for labs and campuses.

## Non-goals (for now)

- Our own 5G core. Use an existing open source core (for example Open5GS or free5GC).
- LTE / 4G, NB-IoT and non-terrestrial networks.

## Repository layout

```
tools/       Python tools: homelab (setup doctor), soak, spec_coverage
docs/        Specs, reports and design notes (see docs/repo-layout.md)
```

The C++ gNB lives in [JSalenger/ocudu](https://github.com/JSalenger/ocudu).

## Checks

Python 3.10+, standard library only for the tools. CI runs each tool's unit tests, `ruff` and `mypy` (see `pyproject.toml`).

```sh
cd tools/<tool> && python3 -m unittest discover -s tests
ruff check tools
```

## Contributing

Issues and pull requests are welcome. Please keep the tool tests and `ruff` green.

## License

Apache License 2.0. See [LICENSE](LICENSE).

## Homelab

See [docs/homelab.md](docs/homelab.md) for the USRP B210 setup doctor and one-command Open5GS + OCUDU bundle.

See [docs/attach-ladder.md](docs/attach-ladder.md) for the per-UE attach ladder built from the gNB pcaps and logs.
