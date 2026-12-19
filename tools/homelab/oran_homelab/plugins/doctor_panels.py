"""Built-in panels fed by `oran-homelab doctor --json`: radio, clock and host/config, one panel each."""

from oran_homelab.panels import FAIL, OK, UNKNOWN, WARN, Panel, Status

RADIO = ("UHD", "UHD images", "B210 on USB", "udev rules", "SoapySDR", "SoapySDR support", "SoapySDR device", "Gain", "Frequency")
CLOCK = ("Clock", "Clock sync", "Clock lock", "GPSDO")
LEVEL = {"PASS": OK, "WARN": WARN, "FAIL": FAIL, "INFO": "info"}


class DoctorPanel(Panel):
    names: tuple = ()
    others = False        # the host panel takes every check no other doctor panel claims
    fill_hint = "Run `oran-homelab doctor --json > runs/doctor.json`."
    stale_after_hours = 24 * 14

    def accepts(self, doc):
        return isinstance(doc, dict) and doc.get("kind") == "doctor" and isinstance(doc.get("results"), list)

    def _mine(self, r):
        n = r.get("name", "")
        if self.others:
            return n not in RADIO + CLOCK and "range" not in n
        return n in self.names or (self.area == "radio" and n.endswith(" range"))

    def status(self, runs):
        if not runs:
            return Status(UNKNOWN, "Doctor has not been run.", hint=self.fill_hint)
        rs = [r for r in runs[-1].doc["results"] if self._mine(r)]
        if not rs:
            return Status(UNKNOWN, "The newest doctor run has no checks for this area.", hint=self.fill_hint)
        n = {lv: sum(LEVEL.get(r.get("status")) == lv for r in rs) for lv in (OK, WARN, FAIL)}
        level = FAIL if n[FAIL] else WARN if n[WARN] else OK
        worst = next((r for lv in (FAIL, WARN) for r in rs if LEVEL.get(r.get("status")) == lv), None)
        summary = f"{n[OK]} pass, {n[WARN]} warn, {n[FAIL]} fail"
        if worst:
            summary += f". {worst.get('name')}: {worst.get('msg', '')}"
        return Status(level, summary, [{"label": "Failing", "value": n[FAIL]}, {"label": "Warnings", "value": n[WARN]}],
                      (worst or {}).get("fix", "") if worst else "")

    def view(self, runs):
        if not runs:
            return [{"type": "text", "text": self.fill_hint}]
        rows = []
        for r in runs[-1].doc["results"]:
            if self._mine(r):
                lv = LEVEL.get(r.get("status"), WARN)
                rows.append([{"text": r.get("status", "?"), "level": lv}, r.get("name", ""), r.get("msg", ""),
                             r.get("fix", "") if lv in (WARN, FAIL) else ""])
        return [{"type": "kv", "items": [["run", runs[-1].id], ["time", runs[-1].time]]},
                {"type": "table", "title": "Checks", "columns": ["Status", "Check", "Message", "Fix"], "rows": rows}]


class RadioDoctor(DoctorPanel):
    id, title, area, order = "doctor-radio", "SDR and driver checks", "radio", 10
    names = RADIO
    description = "UHD, USB link, udev, SoapySDR and RF settings from the doctor."


class ClockDoctor(DoctorPanel):
    id, title, area, order = "doctor-clock", "Clock checks", "clock", 10
    names = CLOCK
    description = "Reference clock, GPSDO and host time checks from the doctor."


class HostDoctor(DoctorPanel):
    id, title, area, order = "doctor-host", "Host and config checks", "host", 10
    others = True
    description = "homelab.toml, gNB config validation, CPU governor and anything else the doctor reports."


PANELS = [RadioDoctor(), ClockDoctor(), HostDoctor()]
