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
