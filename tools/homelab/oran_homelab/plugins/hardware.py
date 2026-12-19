"""Hardware and environment health panels, built from `oran-homelab doctor --json` runs.

One panel per slice of the setup (radio, clock, host, core, NAT, config). Each shows the worst result of its checks, the
history of every check (so a flapping GPS lock or a USB link that renegotiates is visible), and what changed since the
previous run. Run the doctor on a timer (cron or systemd) to give these a history.
"""

from oran_homelab import history
from oran_homelab.panels import FAIL, INFO, OK, UNKNOWN, WARN, Panel, Status

_LEVEL = {"PASS": OK, "WARN": WARN, "FAIL": FAIL, "INFO": INFO}


class DoctorGroup(Panel):
    group = ""
    stale_after_hours = 48
    hint = "Run `oran-homelab doctor --json` into the runs folder (a timer every few minutes gives a history)."

    def accepts(self, doc):
        return isinstance(doc, dict) and doc.get("kind") == "doctor" and isinstance(doc.get("results"), list)

    def _group(self, runs):
        pairs = [({"id": r.id, "time": r.time}, r.doc) for r in runs]
        hw = history.hardware(pairs)
        g = next((g for g in hw["groups"] if g["id"] == self.group), None)
        return hw, g

    def status(self, runs):
        if not runs:
            return Status(UNKNOWN, "No doctor run yet.", hint=self.hint)
        hw, g = self._group(runs)
        if not g:
            return Status(UNKNOWN, "The newest doctor run has no checks for this part.", hint=self.hint)
        bad = [c for c in g["checks"] if c["status"] in ("FAIL", "WARN")]
        flapping = [c["name"] for c in g["checks"] if c["flapping"]]
        level = _LEVEL.get(g["status"], INFO)
        if level == OK and flapping:
            level = WARN
        if bad:
            worst = sorted(bad, key=lambda c: c["status"] != "FAIL")[0]
            summary = f"{worst['name']}: {worst['msg']}"
            hint = worst["fix"] or self.hint
        else:
            summary = f"{len(g['checks'])} check(s) pass"
            hint = ""
        if flapping:
            summary += f" (flapping: {', '.join(flapping)})"
            hint = hint or "A check keeps switching between pass and fail: look for a loose cable, a USB hub or a cron job fighting the setting."
        return Status(level, summary, [{"label": "Checks", "value": len(g["checks"]), "unit": ""}, {"label": "Doctor runs", "value": hw["runs"], "unit": ""}], hint)

    def view(self, runs):
        if not runs:
            return [{"type": "text", "text": self.hint}]
        hw, g = self._group(runs)
        if not g:
            return [{"type": "text", "text": "No checks for this part in the newest run."}]
        rows = []
        for c in g["checks"]:
            hist = "".join({"PASS": "P", "WARN": "W", "FAIL": "F"}.get(s, "i") for s in c["history"])
            note = c["msg"] + (f"  Fix: {c['fix']}" if c["fix"] and c["status"] != "PASS" else "")
            rows.append([{"text": c["status"], "level": _LEVEL.get(c["status"], INFO)}, c["name"] + (" (flapping)" if c["flapping"] else ""), hist, note])
        out = [{"type": "table", "title": "Checks (history: P pass, W warn, F fail, oldest left)", "columns": ["Status", "Check", "History", "Detail"], "rows": rows}]
        changed = [c for c in hw["changes"] if c["name"] in {x["name"] for x in g["checks"]}]
        if changed:
            out.append({"type": "table", "title": "Changed since the previous run", "columns": ["Check", "From", "To"],
                        "rows": [[c["name"], c["from"], {"text": c["to"], "level": "fail" if c["worse"] else "ok"}] for c in changed]})
        return out


class Radio(DoctorGroup):
    id, title, area, group, order = "hw-radio", "SDR (B210 / SoapySDR)", "radio", "sdr", 10
    description = "UHD, FPGA images, USB 3 link, udev rules, SoapySDR device and gain limits."


class Clock(DoctorGroup):
    id, title, area, group, order = "hw-clock", "GPSDO and clock lock", "clock", "clock", 10
    description = "Whether the B210 sees and locks to the external reference (GPSDO or 10 MHz)."


class HostTiming(DoctorGroup):
    id, title, area, group, order = "hw-host", "Host CPU and timing", "host", "host", 10
    description = "CPU frequency governor and host clock sync. Late samples and bad SIB9 time come from here."


class Config(DoctorGroup):
    id, title, area, group, order = "hw-config", "Config, frequency and authorisation", "host", "config", 20
    description = "homelab.toml consistency, ARFCN inside the band, gNB config check, transmit authorisation."


class Core(DoctorGroup):
    id, title, area, group, order = "hw-core", "Open5GS services", "core", "core", 10
    description = "Open5GS installed and running, AMF PLMN and TAC matching the gNB."


class Nat(DoctorGroup):
    id, title, area, group, order = "hw-nat", "Network: IP forwarding and NAT", "core", "nat", 20
    description = "Without forwarding and masquerade the phone attaches but has no internet."


PANELS = [Radio(), Clock(), HostTiming(), Config(), Core(), Nat()]
