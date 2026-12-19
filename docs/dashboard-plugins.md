# Dashboard panels and plugins

`oran-homelab dashboard` is the single home for the gNB setup. The overview page shows one health status, then one card
per area (radio, clock, core, gNB, UEs, tests, spec gaps, host). Every card is made of **panels**. Adding a data source
means adding a panel. You never edit the dashboard itself.

The interface lives in [`tools/homelab/oran_homelab/panels.py`](../tools/homelab/oran_homelab/panels.py).

## Health levels

| level | meaning | counts toward overall health |
|---|---|---|
| `ok` | working | yes |
| `warn` | needs a look | yes |
| `fail` | broken | yes |
| `info` | a number to read, such as spec coverage | no |
| `unknown` | no data yet | no (listed under "No data yet" with what to run) |

An area's level is the worst of its panels. The overall level is the worst of the areas.

## What a data source writes

Any `*.json` file in the runs folder (`--data`, default `~/.oran-homelab/runs`, searched recursively). Give it three
top-level keys so panels can find it and the dashboard can order it:

```json
{"kind": "clock_status", "generated_at": "2026-12-19T18:00:00Z", "label": "bench", "...": "your fields"}
```

## Option 1: a JSON panel (no code)

Save `<runs folder>/panels/clock.panel.json`. It is validated against
[`panel.schema.json`](../tools/homelab/oran_homelab/panel.schema.json), so editors can autocomplete it. A bad file shows up
under "Plugin problems" on the overview and never breaks the page. Example in `tools/homelab/examples/panels/`.

```json
{
  "schema": "oran-panel/1", "id": "gpsdo-lock", "title": "GPSDO lock", "area": "clock",
  "match": {"kind": "clock_status"},
  "health": {"path": "state", "ok": ["locked"], "warn": ["holdover"], "fail": ["unlocked"]},
  "summary": "{state}, {satellites} satellites",
  "metrics": [{"label": "Satellites", "path": "satellites"}],
  "series": [{"title": "Satellites over time", "path": "satellites"}],
  "hint": "Check the GPS antenna has sky view and the 10 MHz cable is seated."
}
```

Paths are dotted (`a.b`), and `*` fans out over a list, so `results.*.status` is every status in `results`.

## Option 2: a Python panel

Put a file in `tools/homelab/oran_homelab/plugins/` (loaded automatically) or in any folder passed with
`oran-homelab dashboard --plugins DIR` (repeatable). Python files are never loaded from the runs folder.

```python
from oran_homelab.panels import Panel, Status, OK, FAIL

class Pcap(Panel):
    id, title, area = "pcap-ladder", "Pcap ladder", "ues"
    description = "Message ladder of the last attach."

    def accepts(self, doc):                       # which JSON documents feed this panel
        return isinstance(doc, dict) and doc.get("kind") == "pcap_ladder"

    def status(self, runs):                       # runs: accepted documents, oldest first
        doc = runs[-1].doc if runs else None
        if not doc:
            return Status("unknown", "No pcap analysed yet.", hint="Run the pcap tool.")
        return Status(OK if doc["complete"] else FAIL, f"{doc['messages']} messages", hint="See the ladder.")

    def view(self, runs):                         # optional detail page: a list of widgets
        return [{"type": "table", "columns": ["Step", "Result"], "rows": [["RRC setup", {"text": "ok", "level": "ok"}]]}]

PANELS = [Pcap()]                                 # or: def register(registry): registry.add(Pcap())
```

A panel whose data is not a file (live monitoring, a socket, a subprocess) overrides `collect(ctx)` and returns its own
`Run(id, time, doc)` objects. `ctx.root` is the runs folder.

Widgets for `view`: `text`, `stat`, `kv`, `table`, `list`, `series` (fields in `WIDGETS` in `panels.py`). A table cell can also carry `"href"` to link out; only `http(s)://` and `#/...` links are followed. The page draws
them, so a panel never writes HTML.

## HTTP API

`/api/overview`, `/api/panel?id=<panel id>` (status plus widgets), `/api/panel-schema`. The older `/api/runs`, `/api/run`,
`/api/diff` and `/api/trend` stay for the Runs page.

## Built-in panels

Python plugins in `tools/homelab/oran_homelab/plugins/`:

| file | panels (area) | fed by |
|---|---|---|
| `hardware.py` | SDR / SoapySDR (radio), GPSDO and clock lock (clock), host CPU and timing (host), config and authorisation (host), Open5GS services (core), IP forwarding and NAT (core) | `oran-homelab doctor --json` |
| `tests.py` | CI attach, soak runs, fuzz results, manual bench tests (tests) | `oran-homelab trace --json`, `oran-soak --json`, `oran_soak.fuzz --into`, `oran_soak.fuzz_run`, bench records |

Run the doctor on a timer (cron or a systemd timer) so the hardware panels have a history: each check shows its last 30
results, and a check that changes state three or more times is marked flapping (usually a loose cable, USB renegotiation
or a service restarting). The doctor reads what the host can see. It does not read live B210 underrun or overflow counters.

### Test history and regression flags

`trace --json`, `oran-soak --json` and the fuzz importer now write `suite` (`ci_attach`, `soak`, `fuzz`), `generated_at` and
`commit` (`GITHUB_SHA`, else the checkout's `git rev-parse HEAD`). Older files without them still load: the suite is guessed
from the content and the time falls back to the file's modification time, but they cannot name commits.

A run is flagged as a regression when the run before it in the same suite was better: it passed and now fails, fewer attach
stages were reached, soak attach success fell by more than 5 points, median throughput fell by more than 30 percent, or a
failure signature appeared that was not there before. The flag names the commits it happened between. If both runs are on the
same commit the result is flagged flaky instead, since the code did not change.

### Nightly fuzz runs

`.github/workflows/fuzz.yml` (nightly at 03:17 UTC, or run it by hand with the seconds per target, an OCUDU ref and a target
list) builds the fork's `tests/fuzz` harnesses with libFuzzer, ASan and UBSan and runs each for a set time through
`python -m oran_soak.fuzz_run`. The `fuzz-result` artifact holds `fuzz.json` (the Fuzz results panel input, plus a `fuzz` block
with executions and coverage per target), the per-target logs and the crash reproducers. Download `fuzz.json` into the dashboard's
runs folder. The job fails when any harness finds a crash, so a finding is not hidden behind a green nightly. If the fork turns private,
set the `ORAN_READ_TOKEN` secret; until then the default token reads it. Replay a reproducer with
`./build/tests/fuzz/<target> crash-file`, or turn it into hex with `tests/fuzz/crash_to_hex.py` in the fork.

`tools/homelab/tests/fixtures/fuzz_real/fuzz-real-01.json` is a real run of this (all 8 harnesses, 120 s each, ASan + UBSan, no
findings; the OCUDU commit is in `fuzz.ocudu_commit`). Use it with `dashboard --data tools/homelab/tests/fixtures/fuzz_real`.

### Manual bench tests

`oran-homelab bench --phone "Pixel 8" --result pass --notes "n78, 38 Mbit/s down"` (result is pass, partial or fail; the
commit defaults to this checkout's HEAD), or the form at the bottom of the dashboard's Test history page. Both write
`<runs folder>/bench/bench-<time>-<phone>.json`, the only place the dashboard writes. The POST endpoint accepts only
`application/json` from the dashboard's own origin. A phone whose latest try is worse than its previous one is flagged.

### Try it without hardware

`python3 tools/homelab/tests/make_demo_data.py` regenerates a week of sample runs (the attach runs are real tracer output;
the rest is invented to trigger every flag). Then `python3 -m oran_homelab dashboard --data tools/homelab/tests/fixtures/dashboard`.
Copy the folder first if you want to try the bench form, since saving writes into it.
