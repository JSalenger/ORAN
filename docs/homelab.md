# Homelab: USRP B210 + Open5GS + OCUDU gNB

`tools/homelab` is a standard-library-only Python 3.11+ tool that gets a USRP B210, Open5GS and an
OCUDU gNB (built from the `JSalenger/ocudu` fork) talking to a phone. **Status: unit tested only; not yet run
against real hardware or a phone.** Expect to report and fix rough edges.

## Quick start (Ubuntu/Debian)

```sh
cd tools/homelab
cp homelab.example.toml homelab.toml     # set country, SIM values, band
python3 -m oran_homelab install-core     # Open5GS from the open5gs PPA
python3 -m oran_homelab doctor           # tells you what is wrong and how to fix it
python3 -m oran_homelab up               # patch core, add SIMs, NAT, render gNB config, start gNB
```

Use `--dry-run` to print every privileged command without running it.

## Commands

| Command | What it does |
|---|---|
| `doctor` | UHD and FPGA images, B210 on USB 3, udev rules, CPU governor, band/ARFCN/gain sanity, the rendered gNB config validated by `gnb --check_config`, regulatory gate, Open5GS services, PLMN/TAC match, IP forwarding, NAT |
| `render` | writes `~/.oran-homelab/gnb.yml` for OCUDU from `homelab.toml` |
| `install-core` | installs Open5GS from `ppa:open5gs/latest` |
| `apply-core` | sets PLMN/TAC in `/etc/open5gs/amf.yaml` and `nrf.yaml` (backs up as `.oran-bak`) and restarts them |
| `program-sim` | writes a `[[sim]]` to a sysmocom card with pySim, then adds the same subscriber to Open5GS (see below) |
| `provision` | adds each `[[sim]]` to the Open5GS database with `open5gs-dbctl` (IMSI, Ki, OPc, APN) |
| `nat` | enables IP forwarding, creates `ogstun` if missing, adds MASQUERADE and FORWARD rules for the UE subnet |
| `report` | one redacted support archive (`.zip`) plus a standalone `report.html`: doctor, attach trace, newest soak and spec-coverage outputs, log tails. IMSI/IMEI, keys, secrets, IPs and MACs are replaced by stable placeholders (`IMSI-1`, `IP-2`). `--no-redact` keeps them. Flags: `--out`, `--soak`, `--spec`, `--gnb-log`, `--core-log` |
| `schema` | `schema` lists output kinds, `schema KIND` prints a versioned JSON schema, `schema validate FILE` checks a diagnostic output |
| `trace` | reads the gNB log (and optional Open5GS logs) and prints how far a phone attach got, the likely cause where it stopped, known failure signatures, and possible unsupported spec features. `--json out.json` writes a machine-readable report |
| `selftest` | hardware-free test: renders ZMQ configs, starts the gNB and srsUE (from srsRAN_4G) against local Open5GS, waits, then runs `trace`. Exits 1 if the attach did not complete |
| `check-config` | renders the gNB config and has `gnb --check_config` validate it without opening the radio, then explains any rejection in plain language (needs a `gnb` built from the JSalenger/ocudu fork) |
| `gaps` | what the gNB is still missing, ranked by how much it matters: `gaps` (list), `gaps snapshot`, `gaps issues [--create]`. See [Missing features](#missing-features) |
| `dashboard` | serves a local web page over a folder of JSON outputs (`trace --json`, `doctor --json`, `spec_coverage scan --json`, `oran-soak --json`, the fuzz importer): spec coverage by protocol, failures by stage and signature with example log lines, and diffs between two runs. See [Diagnostics dashboard](#diagnostics-dashboard) |
| `up` | all of the above in order, runs the doctor, then starts `gnb` (refuses if any check fails) |

## Attach tracer

```sh
python3 -m oran_homelab trace --core-log /var/log/open5gs/amf.log --json attach.json
```

The generated gNB config turns on RRC and NGAP logging at info level, so the tracer can follow the attach
(RRCSetupRequest, NAS exchange, security mode, context setup, PDU session). The JSON report is meant for the two
long-term registers: `signatures` (where the RAN fails) and `possible_spec_gaps` (log lines that look like
unsupported features). Message names and log wording come from reading the OCUDU source; the matching rules are
untested against a live log and will need tuning on first use.

## Transmit authorisation

The doctor fails until `site.authorised = true` and `site.country` is set. Operating a cellular base station
without a licence is illegal in most places. The regulatory text in the tool is a short hint, not legal advice, and
the band table is not a statement that a band is legal. Cabled operation through attenuators into a shielded
box is the safe way to start.

## Known limits

- `nat` rules are not persistent across reboots. Run `oran-homelab persist-nat` to install `oran-homelab-nat.service`, which restores IP forwarding and the UE subnet rules at boot and removes them when stopped. `oran-homelab unpersist-nat` disables and deletes it (IP forwarding stays on).
- Assumes Open5GS on the same host as the gNB (AMF NGAP on `127.0.0.5`).
- FR1 bands n1, n3, n7, n8, n20, n28, n38, n40, n41, n48, n77, n78; 5 to 20 MHz.
- Not covered yet: programmable-SIM writer steps (see your SIM vendor's tool), GPSDO wiring, Docker.

## Tests

`python3 -m unittest discover -s tools/homelab/tests`

## Programming sysmocom SIM cards

`oran-homelab program-sim` writes one `[[sim]]` entry (IMSI, Ki, OPc, optional `iccid`) to a programmable card with
`pySim-prog.py` and then adds the same subscriber to Open5GS, so both sides always agree.

```
export SIM_ADM1=12345678               # the 8 digit ADM1 PIN printed on the card pack
oran-homelab program-sim               # prints the command only, nothing is written
oran-homelab program-sim --write       # really programs the card, then updates Open5GS
```

Options: `--sim-index N` (which `[[sim]]`, default 0), `--reader N` (PC/SC reader), `--card-type`
(`sysmoUSIM-SJS1`, `sysmoISIM-SJA2` default, `sysmoISIM-SJA5`). `--dry-run` never writes, even with `--write`.

Safety: a card locks for good after three wrong ADM1 attempts and a write cannot be undone, so the default only prints
the command with the PIN masked. The PIN is read from `SIM_ADM1`, never from `homelab.toml`. Open5GS is only changed when
pySim reports success. Needs pySim (https://github.com/osmocom/pysim) and a PC/SC reader with `pcscd`. The pySim options
are written from its documented command line and have not been run against a real card.

## External 10 MHz reference and GPSDO

Set `radio.clock = "external"` (10 MHz reference on REF IN) or `"gpsdo"` in `homelab.toml`. `render` then writes
`clock:` and `sync:` in the gNB's `ru_sdr` section and drops nothing else. `doctor` opens the B210 with
`uhd_usrp_probe --args type=b200,clock_source=<source>,time_source=<source>` and fails with a plain-language fix when UHD
reports no lock, or when `gpsdo` is chosen and no GPSDO is present. The failure text it looks for was written from memory
of UHD's messages and has not been tested on a B210 with a reference or GPSDO attached.

## Experimental: LimeSDR, bladeRF and other SoapySDR radios

OCUDU has an experimental SoapySDR radio (`device_driver: soapy`, ocudu fork PR 12). It has only been tested
against a mock device, never real hardware, so the B210 stays the supported path.

1. Build the gNB with `-DENABLE_SOAPY=ON` (needs `libsoapysdr-dev`) and install `soapysdr-tools` plus the module
   of your radio (`soapysdr-module-lms7` for LimeSDR, `soapysdr-module-bladerf` for bladeRF).
2. In `homelab.toml` set `radio.device = "limesdr"` or `"bladerf"`. For any other radio use `"soapy"` with
   `radio.soapy_driver` set to the driver that `SoapySDRUtil --find` prints. Add `radio.soapy_args = "serial=..."` if
   two radios are plugged in.
3. `oran-homelab doctor` then runs `SoapySDRUtil --find` instead of the UHD and USB checks, always shows the
   experimental warning, checks that the configured driver was found, and checks the band and gains against the
   limits of that radio (these are conservative hints, not datasheet values). `render` writes the matching
   `ru_sdr` section.

## Diagnostics dashboard

The dashboard opens on an overview with one health status for the whole setup (radio, clock, core, gNB, UEs, tests, spec gaps, host). New data sources plug in as panels without editing the dashboard: see [Dashboard panels and plugins](dashboard-plugins.md).

```
python3 -m oran_homelab doctor --json ~/.oran-homelab/runs/doctor-1.json
python3 -m oran_homelab trace  --json ~/.oran-homelab/runs/attach-1.json
python3 -m oran_homelab dashboard            # http://127.0.0.1:8765/
python3 -m oran_homelab dashboard --data docs/spec-coverage   # any folder of tool JSON
```

Drop any of the tools' JSON files into the folder (`--data`, default `~/.oran-homelab/runs`); the kind is detected from the
content and a reload picks up new files. Runs are ordered by the time inside the file (`generated_at`, or the spec scan's commit date),
falling back to the file's modification time. The page shows trends over time, one view per run kind, and a compare view that
diffs two runs of the same kind (stage progress, signature counts, new and resolved failures, spec items whose status changed).
It listens on this machine only unless you pass `--host`; it has no login and shows raw log lines, so keep it off untrusted networks.
It uses only the Python standard library and loads nothing from the internet.

## Install and support reports

```sh
pip install .                  # from the repo root; one command, `oran-homelab`
oran-homelab doctor --json runs/doctor.json
oran-homelab soak scenarios/mock.toml --json runs/soak.json     # tools/soak, via the same entry point
oran-homelab spec-coverage scan ../ocudu --json runs/spec.json  # tools/spec_coverage
oran-homelab report --data runs --out support.zip               # support.zip + support.html
```

Every diagnostic JSON carries `kind` and `schema_version`; schemas ship in the package
(`oran_homelab/schemas/<kind>-<version>.schema.json`). A breaking change bumps the version and adds a new schema
file, so archived reports stay checkable. Redaction is pattern based: read an archive before sending it outside your organisation.

## Missing features

One list of everything the gNB lacks, so you do not have to remember it. It merges the newest spec coverage scan
(message level and IE level), `docs/revisit.md`, the newest failure register run and the newest doctor run in the runs
folder. Every item gets a tier:

| tier | meaning |
|---|---|
| `blocker` | blocks a phone attach or data path (a failed doctor check, an attach that stops, an untested hardware path) |
| `homelab` | matters for a homelab gNB |
| `lab` | matters for a lab or research customer (mobility, trace, beam management) |
| `later` | enterprise or later |
| `niche` | multicast, relay, sidelink, satellite: probably never |

```bash
python3 -m oran_homelab gaps --data docs/spec-coverage              # blockers and homelab items, grouped by area
python3 -m oran_homelab gaps --tier niche --protocol ngap --limit 50 # everything for one protocol
python3 -m oran_homelab dashboard --data docs/spec-coverage         # then open http://127.0.0.1:8765/gaps
```

- **Tiers** come from `oran_homelab/catalog/gap_rules.json` (first matching rule wins) and from the phone-attach seed
  findings in the scan. In `docs/revisit.md`, add `<!-- tier: homelab -->` inside an item to set its tier.
- **Trend:** the page and `/api/gaps/trend` draw open items per tier and per protocol for every scan in the runs
  folder. `gaps snapshot` appends today's totals (all sources) to `gaps-history.jsonl`; run it from cron or after a scan.
- **Auto-update:** drop a new scan JSON in the runs folder (or edit `revisit.md`) and the open page reloads within 15 s.
- **GitHub issues:** each item links to its issue. Items with none link to a prefilled "new issue" page, nothing is
  created until you submit it. `gaps issues` counts items without an issue, and `gaps issues --create --tier homelab
  --limit 20` opens them with the `gh` CLI and records them in `gap-issues.json` in the runs folder (hand-edit that
  file to link an existing issue: `{"revisit/hardware": 42}`). `--repo` changes the target repository.
- **Dashboard panel:** `oran_homelab/plugins/gaps.py` is the "Missing features" panel (area `spec`) for the panel
  overview described in [dashboard-plugins.md](dashboard-plugins.md). Table cells with an `href` are links.

The scanner is name-based, so a gap is "where to look", and bench testing is the proof.

The overview rolls every panel up into one health level. Hardware and environment health (from the doctor, with history), test history
with regression flags between commits, and manual phone bench tests (`oran-homelab bench`) are described in
[dashboard-plugins.md](dashboard-plugins.md).
