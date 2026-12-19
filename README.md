# ORAN

Open source 5G software: an O-RAN aligned gNB split into a **Central Unit (CU)** and a **Distributed Unit (DU)**.

> Status: early skeleton. Nothing here is usable on air yet.

## Goals

- Build a standards based 5G NR gNB split per 3GPP TS 38.401 (option 2, F1 interface) and the O-RAN architecture.
- **CU-CP**: RRC, PDCP-C, NGAP towards the 5G core (AMF), F1AP towards the DU, E1AP towards the CU-UP.
- **CU-UP**: SDAP, PDCP-U, GTP-U (N3 towards the UPF, F1-U towards the DU).
- **DU**: RLC, MAC and scheduler, High-PHY, with the O-RAN 7.2x fronthaul (eCPRI, C/U/S/M-plane) to a Radio Unit.
- O-RAN interfaces where they fit: E2 to a Near-RT RIC, O1 for management.
- Clean, testable, modular code that runs on commodity x86 and ARM Linux servers.

## Non-goals (for now)

- Our own 5G core. Use an existing open source core (for example Open5GS or free5GC) for testing.
- LTE / 4G, NB-IoT and non-terrestrial networks.
- Hardware acceleration offload beyond well-defined plug-in points.

## Repository layout

```
apps/        Executables: oran-cu, oran-du
lib/         Libraries, one directory per component (common, later f1ap, rrc, pdcp, rlc, mac, ...)
tests/       Unit tests (GoogleTest), mirroring lib/
cmake/       Shared CMake helpers
docs/        Design notes
```

## Building

Requirements: a C++20 compiler (GCC 11+ or Clang 14+), CMake 3.22+, Ninja (recommended).

```sh
cmake --preset release
cmake --build --preset release
ctest --preset release
```

Other presets: `debug`, and `asan` (AddressSanitizer + UBSan). Without presets:

```sh
cmake -S . -B build -G Ninja -DCMAKE_BUILD_TYPE=Release
cmake --build build
ctest --test-dir build --output-on-failure
```

GoogleTest is downloaded at configure time. Set `-DORAN_BUILD_TESTS=OFF` to skip it.

## Contributing

Issues and pull requests are welcome. Please run `clang-format` on changed files and keep `ctest` green.

## License

Apache License 2.0. See [LICENSE](LICENSE).

## Homelab

See [docs/homelab.md](docs/homelab.md) for the USRP B210 setup doctor and one-command Open5GS + OCUDU bundle.
