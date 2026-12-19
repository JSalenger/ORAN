# Two-repo layout

ORAN does not contain a gNB implementation. The RAN code lives in a fork of OCUDU; this repo holds everything around it.

| Repo | Holds |
|------|-------|
| [JSalenger/ocudu](https://github.com/JSalenger/ocudu) (fork of gitlab.com/ocudu/ocudu, default branch `dev`) | The CU-CP/CU-UP/DU implementation in C++, its build, unit tests and the C++ CI. Spec-feature work (for example SIB support) lands here as PRs. |
| JSalenger/ORAN (this repo) | Specs and gap analyses, the Python tools (`tools/homelab` setup doctor and bundle, `tools/soak` soak harness, `tools/spec_coverage` scanner), reports in `docs/`, and their CI. |

Rules of thumb:

- If it is compiled into the gNB, it goes in the fork.
- If it configures, measures, scans or documents a gNB, it goes here.
- The fork's CI builds and tests OCUDU. This repo's CI tests the Python tools. The spec coverage scan runs in the fork's CI and uses the scanner from here.
- The earlier from-scratch C++ skeleton (`apps/cu`, `apps/du`, `lib/common`) was removed on 2026-12-19. It was only placeholders. See git history if you need it.
