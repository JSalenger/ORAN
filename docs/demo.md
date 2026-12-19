# Demo and status snapshot

`oran-homelab dashboard --demo` serves a status page that needs no hardware. `oran-homelab dashboard --snapshot demo.html`
writes the same page as one self-contained file that can be hosted anywhere static (GitHub Pages, an artifact, a USB stick).

What is on it:

- **Overview:** every feature with the strongest evidence we have (simulated attach in CI, unit tested, written but untested,
  not built), and a standing note that nothing has been tested over the air.
- **Attach replay:** the real gNB and Open5GS logs from the CI simulated attach (srsUE over ZMQ), replayed with a stage
  checklist and a message ladder. It is a recording, not a live run.
- **Soak run:** a run of the `oran-soak` mock backend. This is a simulated RAN, labelled as such on the page.
- **Spec gaps:** coverage per protocol from `tools/spec_coverage`, and a filterable list of missing messages, SIBs and MAC CEs.
- **Work landed** and **How to use this** (how to pick the work back up later).

With `--demo`, the raw run viewer is at `/dashboard`, fed with the same recorded runs.

## Updating the recorded data

    python3 tools/homelab/demo_refresh.py --spec docs/spec-coverage/ocudu-dev.json

This rebuilds `tools/homelab/oran_homelab/demo_data/` from the fixtures in `tools/homelab/tests/fixtures/`, a fresh mock soak
run and the spec JSON. `demo_data/progress.json` is hand-written: edit it when a feature moves to a stronger evidence level
or a PR lands. Move a feature from "written, untested" only when a test of that behaviour exists, and keep the
over-the-air note until a real over-the-air test has been done.

The demo runs in `demo_data/runs/` use the dashboard's data-folder format (`kind`, `generated_at`, `label`), so they also
work as a template for new data sources.

## Hosting on GitHub Pages

`.github/workflows/pages.yml` publishes the snapshot on every push to `main`, after each run of the simulated attach job,
and on manual dispatch. It downloads the `attach-logs` artifact of the newest successful attach run on `main` and rebuilds the
attach replay from those real logs (`demo_refresh.py --attach-gnb-log ... --attach-core-log ...`); if there is no run or the
artifact expired it publishes the committed recording. Soak and fuzz panels still show the recorded or "no data" state
until real runs are uploaded as artifacts.

One-time setting: repo Settings > Pages > Build and deployment > Source = **GitHub Actions**.
