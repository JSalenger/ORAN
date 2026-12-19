"""Live gNB monitor: follows a running OCUDU gNB's log and JSON metrics and keeps per-UE state, alerts and an event feed.

Inputs (both optional, both only read):
  - the gNB log (`--gnb-log`, the same file `trace` reads): attach progress per UE, errors, known failure signatures
  - the gNB JSON metrics (`--metrics-json`, from `metrics.enable_json: true`): per-UE RSRP/SNR/CQI/BLER/throughput
    and cell counters. One JSON report per line; reports are found by their `ue_list` / `cell_metrics` keys, so a
    wrapper object around the scheduler report is fine.

Standard library only. `Monitor` is pure (feed it lines, ask for a snapshot), `Tailer` follows a file.
"""

import json
import os
import re
import threading
import time
from typing import Any
from collections import deque

from .trace import GAP_PATTERN, SIGNATURES

# Alert thresholds. Defaults are conservative starting points for a lab cell; override with Monitor(thresholds=...).
THRESHOLDS = {
    "bler_warn": 10.0,        # percent, per direction, over one report period (the usual HARQ target is 10%)
    "bler_bad": 30.0,
    "bler_min_samples": 10,   # transport blocks in the period before a BLER is trusted
    "snr_warn": 5.0,          # dB, PUSCH
    "snr_bad": 0.0,
    "rsrp_warn": -70.0,       # dB, PUSCH (as reported by the gNB, relative to full scale)
    "cqi_warn": 4,
    "stuck_s": 10.0,          # seconds a UE may sit in one attach state before it counts as stuck
    "metrics_stale_s": 5.0,   # seconds without a metrics report while the gNB log is alive
    "log_alert_active_s": 60.0,
    "cell_alert_hold_s": 30.0,  # a growing cell counter keeps its alert up this long after the last growth
}

TS = re.compile(r"^(\d{4}-\d\d-\d\dT[\d:.]+)")
UE = re.compile(r"\bue=(\d+)(?: c-rnti=(0x[0-9a-fA-F]+))?")
LEVEL = re.compile(r"^\S+ \[(\S+\s*)\] \[([A-Z])\]")

# (regex, event text, new attach state or None). First match wins. States in attach order:
STATES = ["rrc_connecting", "rrc_connected", "registering", "securing", "context_ready", "connected", "releasing", "released"]
LOG_RULES = [
    (re.compile(r"rrcSetupRequest"), "RRC setup request", "rrc_connecting"),
    (re.compile(r"rrcSetupComplete"), "RRC connected", "rrc_connected"),
    (re.compile(r"InitialUEMessage"), "Registration sent to the AMF", "registering"),
    (re.compile(r"securityModeComplete"), "Security mode complete", "securing"),
    (re.compile(r'"Initial Context Setup Procedure" finished successfully'), "Context set up (registered)", "context_ready"),
    (re.compile(r'"PDU Session Resource Setup Procedure" finished successfully'), "PDU session up, data path ready", "connected"),
    (re.compile(r"UE did not request a PDU session"), "No PDU session requested, gNB releasing UE", "releasing"),
    (re.compile(r"DCCH DL rrcRelease"), "RRC release sent", "releasing"),
    (re.compile(r'"UE Context Release Procedure".*finished successfully'), "UE context released", "released"),
]
# Each attach state can only move forward within one attach; a late duplicate line must not move it back.
RANK = {s: i for i, s in enumerate(STATES)}


def _parse_ts(line: str) -> str:
    m = TS.match(line)
    return m.group(1) if m else ""


class Monitor:
    def __init__(self, thresholds: dict | None = None, clock=time.monotonic, max_events: int = 300, history: int = 120):
        self.th = {**THRESHOLDS, **(thresholds or {})}
        self.clock = clock
        self.lock = threading.RLock()
        self.ues: dict[int, dict[str, Any]] = {}
        self.events: deque = deque(maxlen=max_events)
        self.alerts: dict[str, dict[str, Any]] = {}
        self.cells: dict[int, dict] = {}
        self.gnb: dict[str, Any] = {"ng_setup": None, "f1_up": None, "feed": "", "log_lines": 0, "metrics_reports": 0, "last_log": None, "last_metrics": None, "last_log_ts": "", "last_metrics_ts": ""}
        self.seq = 0
        self.history = history
        self._cell_prev: dict[int, dict] = {}
        self._sigs = [(re.compile(rx), sid, hint) for rx, sid, hint in SIGNATURES]

    # ---- helpers -------------------------------------------------------------------------------------------------
    def _event(self, ts: str, kind: str, text: str, ue: int | None = None, severity: str = "info"):
        self.seq += 1
        self.events.append({"seq": self.seq, "ts": ts, "kind": kind, "ue": ue, "text": text, "severity": severity})

    def _ue(self, idx: int, ts: str = "") -> dict:
        u = self.ues.get(idx)
        if u is None:
            u = self.ues[idx] = {"ue": idx, "rnti": None, "state": "unknown", "since": self.clock(), "state_ts": ts, "nas_msgs": 0, "pdu_session": False,
                                 "metrics": None, "hist": {"dl_brate": deque(maxlen=self.history), "ul_brate": deque(maxlen=self.history),
                                                           "snr": deque(maxlen=self.history), "dl_bler": deque(maxlen=self.history)}}
        return u

    def _set_alert(self, key: str, severity: str, title: str, detail: str, active: bool = True, ue: int | None = None, ts: str = ""):
        a = self.alerts.get(key)
        now = self.clock()
        if a is None:
            if not active:
                return
            a = self.alerts[key] = {"key": key, "severity": severity, "title": title, "detail": detail, "ue": ue, "count": 0, "first_ts": ts, "last_ts": ts,
                                    "active": False, "last": now}
            self._event(ts, "alert", f"{title}: {detail}" if detail else title, ue, severity)
        elif active and not a["active"]:
            self._event(ts, "alert", f"{title}: {detail}" if detail else title, ue, severity)
        elif not active and a["active"]:
            self._event(ts, "alert_cleared", f"cleared: {title}", ue, "info")
        if active:
            a["count"] += 1
            a["last"], a["last_ts"] = now, ts or a["last_ts"]
            a["severity"], a["detail"] = severity, detail
        a["active"] = active

    # ---- gNB log -------------------------------------------------------------------------------------------------
    def feed_log(self, line: str):
        line = line.rstrip("\n")
        if not line.strip():
            return
        with self.lock:
            ts = _parse_ts(line)
            self.gnb["log_lines"] += 1
            self.gnb["last_log"], self.gnb["last_log_ts"] = self.clock(), ts or self.gnb["last_log_ts"]
            if "NGSetupResponse" in line or '"NG Setup Procedure" finished successfully' in line:
                self.gnb["ng_setup"] = True
                if not any(e["kind"] == "ng_setup" for e in self.events):
                    self._event(ts, "ng_setup", "NG Setup with the AMF succeeded")
            for rx, sid, hint in self._sigs:
                if rx.search(line):
                    if sid in ("amf_unreachable", "sctp_socket_failed", "ng_setup_failed", "sctp_failed"):
                        self.gnb["ng_setup"] = False
                    self._set_alert(f"sig:{sid}", "bad", sid.replace("_", " "), hint, ts=ts)
            m = UE.search(line)
            if m:
                self._ue_line(line, ts, int(m.group(1)), m.group(2))
            level = LEVEL.match(line)
            if level and level.group(2) in "EW" and not any(a["key"].startswith("sig:") and a["last_ts"] == ts for a in self.alerts.values()):
                body = line.split("] ", 2)[-1].strip()[:160]
                comp = level.group(1).strip()
                self._set_alert(f"log:{level.group(2)}:{comp}:{re.sub(r'[0-9]+', '#', body)[:80]}", "warn",  # generic log errors are only a lead; known failure signatures (above) are the serious ones
                                f"{comp} {'error' if level.group(2) == 'E' else 'warning'}", body, ts=ts)
            elif GAP_PATTERN.search(line):
                self._set_alert("gap:" + re.sub(r"[0-9]+", "#", line)[:80], "warn", "Possible unsupported spec feature", line.strip()[:160], ts=ts)

    def _ue_line(self, line: str, ts: str, idx: int, rnti: str | None):
        for rx, text, state in LOG_RULES:
            if not rx.search(line):
                continue
            u = self.ues.get(idx)
            if state == "rrc_connecting" and u and u["state"] in ("releasing", "released", "connected", "context_ready", "registering", "securing", "rrc_connected", "rrc_connecting"):
                # A fresh RRC setup request on a known index starts a new attach, so the old state must not survive.
                if u["state"] in ("releasing", "released") or u["state"] != "rrc_connecting":
                    del self.ues[idx]
            u = self._ue(idx, ts)
            if rnti:
                u["rnti"] = int(rnti, 16)
            if RANK.get(state, -1) >= RANK.get(u["state"], -1) or u["state"] == "unknown":
                if u["state"] != state:
                    u["state"], u["since"], u["state_ts"] = state, self.clock(), ts
                if state == "connected":
                    u["pdu_session"] = True
            sev = "warn" if state == "releasing" and "PDU" in text else "info"
            self._event(ts, "attach", text, idx, sev)
            if "UE did not request a PDU session" in line:
                self._set_alert(f"ue{idx}:no_pdu", "warn", f"UE {idx} never requested a PDU session", "Check the APN/DNN on the phone or SIM against the Open5GS subscriber.", ue=idx, ts=ts)
            return
        if "UplinkNASTransport" in line and "Tx PDU" in line:
            u = self._ue(idx, ts)
            u["nas_msgs"] += 1

    # ---- gNB JSON metrics ------------------------------------------------------------------------------------------
    def feed_metrics_line(self, line: str) -> bool:
        start = line.find("{")
        if start < 0:
            return False
        try:
            doc = json.loads(line[start:])
        except ValueError:
            return False
        return self.feed_metrics(doc)

    def feed_metrics(self, doc) -> bool:
        du_high = doc.get("du", {}).get("du_high") if isinstance(doc, dict) and isinstance(doc.get("du"), dict) else None
        if isinstance(du_high, dict) and isinstance(du_high.get("f1ap"), dict):
            with self.lock:  # the DU report: F1 link state to the CU
                up = bool(du_high["f1ap"].get("connected"))
                self.gnb["f1_up"] = up
                self._set_alert("f1_down", "bad", "F1 link between DU and CU is down", "Check the CU-CP is running and the F1-C address matches.", active=not up, ts=str(doc.get("timestamp", "")))
        found = list(_find_cells(doc))
        if not found:
            return False
        with self.lock:
            ts = str(doc.get("timestamp", "")) if isinstance(doc, dict) else ""
            self.gnb["metrics_reports"] += 1
            self.gnb["last_metrics"], self.gnb["last_metrics_ts"] = self.clock(), str(ts)
            self._set_alert("metrics_stale", "warn", "Metrics stopped", "", active=False)
            seen = set()
            for cell in found:
                self._cell(cell.get("cell_metrics") or {}, ts)
                for um in cell.get("ue_list") or []:
                    if isinstance(um, dict) and "ue" in um:
                        seen.add(self._ue_metrics(um, ts))
                for ev in cell.get("event_list") or []:
                    if isinstance(ev, dict):
                        self._event(str(ts), "sched", f"scheduler: {ev.get('event_type')} rnti=0x{int(ev.get('rnti', 0)):x}")
        return True

    def _ue_metrics(self, um: dict, ts: str) -> int:
        idx = int(um["ue"])
        u = self._ue(idx, ts)
        if um.get("rnti") is not None:
            u["rnti"] = int(um["rnti"])
        if u["state"] == "unknown":
            u["state"] = "connected"  # attached before the monitor started: metrics only exist for scheduled UEs
        dl_ok, dl_nok, ul_ok, ul_nok = (int(um.get(k, 0) or 0) for k in ("dl_nof_ok", "dl_nof_nok", "ul_nof_ok", "ul_nof_nok"))
        th = self.th

        def bler(ok, nok):
            return round(100.0 * nok / (ok + nok), 1) if ok + nok >= th["bler_min_samples"] else None

        rsrp = um.get("pusch_rsrp_db")
        if isinstance(rsrp, (int, float)) and rsrp <= -99.9:
            rsrp = None  # OCUDU clamps to -99.9 when it has no PUSCH measurement in the period (seen in the first real CI capture)
        m = {"ts": ts, "rsrp": rsrp, "snr": um.get("pusch_snr_db"), "pucch_snr": um.get("pucch_snr_db"), "cqi": um.get("cqi"),
             "dl_mcs": um.get("dl_mcs"), "ul_mcs": um.get("ul_mcs"), "dl_brate": float(um.get("dl_brate", 0) or 0), "ul_brate": float(um.get("ul_brate", 0) or 0),
             "dl_bler": bler(dl_ok, dl_nok), "ul_bler": bler(ul_ok, ul_nok), "dl_tb": dl_ok + dl_nok, "ul_tb": ul_ok + ul_nok, "ta_ns": um.get("ta_ns"), "phr": um.get("last_phr"),
             "dl_ri": um.get("dl_ri"), "bsr": um.get("bsr")}
        u["metrics"] = m
        h = u["hist"]
        h["dl_brate"].append(m["dl_brate"])
        h["ul_brate"].append(m["ul_brate"])
        h["snr"].append(m["snr"])
        h["dl_bler"].append(m["dl_bler"])
        k = f"ue{idx}:"
        for d in ("dl", "ul"):
            b = m[d + "_bler"]
            sev = "bad" if b is not None and b >= th["bler_bad"] else "warn" if b is not None and b >= th["bler_warn"] else None
            self._set_alert(k + d + "_bler", sev or "warn", f"UE {idx} {d.upper()} BLER high", f"{b}% over {m[d + '_tb']} blocks" if b is not None else "", active=sev is not None, ue=idx, ts=ts)
        snr = m["snr"]
        sev = None if snr is None else "bad" if snr <= th["snr_bad"] else "warn" if snr < th["snr_warn"] else None
        self._set_alert(k + "snr", sev or "warn", f"UE {idx} uplink SNR low", f"{snr} dB (gain, antenna placement or distance)" if snr is not None else "", active=sev is not None, ue=idx, ts=ts)
        rsrp = m["rsrp"]
        self._set_alert(k + "rsrp", "warn", f"UE {idx} uplink RSRP low", f"{rsrp} dB" if rsrp is not None else "", active=rsrp is not None and rsrp < th["rsrp_warn"], ue=idx, ts=ts)
        cqi = m["cqi"]
        self._set_alert(k + "cqi", "warn", f"UE {idx} downlink CQI low", f"CQI {cqi}", active=isinstance(cqi, (int, float)) and 0 <= cqi < th["cqi_warn"], ue=idx, ts=ts)
        return idx

    def _cell(self, cm: dict, ts: str):
        if not cm:
            return
        pci = int(cm.get("pci", 0))
        prev = self._cell_prev.get(pci, {})
        self._cell_prev[pci] = dict(cm)
        c = self.cells[pci] = {"pci": pci, "ts": ts, **{k: cm.get(k) for k in ("error_indication_count", "average_latency", "max_latency", "failed_dl_pdcch", "failed_ul_pdcch",
                                                                                 "msg3_nof_ok", "msg3_nof_nok", "msg3_nof_dtx", "total_prach_preambles", "late_dl_harqs", "late_ul_harqs")}}
        # The counters are cumulative in a run, so only growth between two reports is an alert.
        for key, title, hint in (("error_indication_count", "Scheduler error indications", "The MAC reported errors to the scheduler: usually the radio falling behind (USB, CPU governor)."),
                                 ("msg3_nof_nok", "Msg3 failures", "UEs are sending PRACH but the gNB cannot decode their first uplink message: rx_gain, timing or clock offset."),
                                 ("msg3_nof_dtx", "Msg3 not received", "PRACH heard, Msg3 not: UE too weak on the uplink or too far."),
                                 ("failed_dl_pdcch", "Failed DL PDCCH allocations", "Control channel is congested or CORESET too small."),
                                 ("failed_ul_pdcch", "Failed UL PDCCH allocations", "Control channel is congested or CORESET too small.")):
            grew = prev and (cm.get(key) or 0) > (prev.get(key) or 0)
            if grew:  # cleared by tick() once the counter has been quiet for cell_alert_hold_s
                self._set_alert(f"cell{pci}:{key}", "warn", f"Cell {pci}: {title}", f"now {cm.get(key)}. {hint}", ts=ts)

    # ---- output ----------------------------------------------------------------------------------------------------
    def tick(self):
        """Time-based alerts. Called by snapshot(); separate so a test can drive it with a fake clock."""
        now = self.clock()
        for u in self.ues.values():
            if u["state"] in ("rrc_connecting", "rrc_connected", "registering", "securing", "context_ready") and now - u["since"] > self.th["stuck_s"]:
                self._set_alert(f"ue{u['ue']}:stuck", "bad", f"UE {u['ue']} stuck in {u['state']}", f"for {int(now - u['since'])} s. Run `trace` for the likely cause.", ue=u["ue"], ts=u["state_ts"])
            else:
                self._set_alert(f"ue{u['ue']}:stuck", "bad", "", "", active=False, ue=u["ue"])
        g = self.gnb
        stale = g["last_metrics"] is not None and g["last_log"] is not None and now - g["last_metrics"] > self.th["metrics_stale_s"] and now - g["last_log"] < self.th["metrics_stale_s"] * 2
        self._set_alert("metrics_stale", "warn", "Metrics stopped", "the gNB log is moving but no metrics report arrived. Is metrics.enable_json still on?", active=bool(stale))
        for a in self.alerts.values():
            hold = self.th["cell_alert_hold_s"] if a["key"].startswith("cell") else self.th["log_alert_active_s"]
            if a["key"].startswith(("log:", "gap:", "sig:", "cell")) and a["active"] and now - a["last"] > hold:
                a["active"] = False

    def snapshot(self, since: int = 0) -> dict:
        with self.lock:
            self.tick()
            ues = []
            for u in sorted(self.ues.values(), key=lambda x: x["ue"]):
                d = {k: v for k, v in u.items() if k not in ("hist", "since")}
                d["age_s"] = round(self.clock() - u["since"], 1)
                d["hist"] = {k: list(v) for k, v in u["hist"].items()}
                ues.append(d)
            alerts = sorted(self.alerts.values(), key=lambda a: (not a["active"], a["severity"] != "bad", -a["last"]))
            g = self.gnb
            return {"gnb": {"ng_setup": g["ng_setup"], "f1_up": g["f1_up"], "feed": g["feed"], "log_lines": g["log_lines"], "metrics_reports": g["metrics_reports"],
                            "log_age_s": None if g["last_log"] is None else round(self.clock() - g["last_log"], 1),
                            "metrics_age_s": None if g["last_metrics"] is None else round(self.clock() - g["last_metrics"], 1),
                            "last_log_ts": g["last_log_ts"], "last_metrics_ts": g["last_metrics_ts"]},
                    "ues": ues, "cells": list(self.cells.values()),
                    "totals": {"dl_brate": sum((u["metrics"] or {}).get("dl_brate", 0) for u in self.ues.values() if u["state"] != "released"),
                              "ul_brate": sum((u["metrics"] or {}).get("ul_brate", 0) for u in self.ues.values() if u["state"] != "released"),
                              "connected": sum(u["state"] == "connected" for u in self.ues.values())},
                    "alerts": [{k: v for k, v in a.items() if k != "last"} for a in alerts],
                    "events": [e for e in self.events if e["seq"] > since], "seq": self.seq}


def _find_cells(doc, depth: int = 0):
    """Yield every dict that holds a scheduler cell report (`cell_metrics` and/or `ue_list`), wherever it is nested."""
    if depth > 6:
        return
    if isinstance(doc, dict):
        if isinstance(doc.get("cell_metrics"), dict) or isinstance(doc.get("ue_list"), list):
            yield doc
            return
        for v in doc.values():
            yield from _find_cells(v, depth + 1)
    elif isinstance(doc, list):
        for v in doc:
            yield from _find_cells(v, depth + 1)


class Tailer:
    """Follows a text file like `tail -F`: survives truncation and replacement, and waits for the file to appear."""

    def __init__(self, path: str, callback, from_start: bool = False, poll: float = 0.5):
        self.path, self.callback, self.poll = path, callback, poll
        self._pos: int | None = None if not from_start else 0
        self._ino: int | None = None
        self._buf = b""
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def poll_once(self) -> int:
        """Read whatever was appended since the last call; returns the number of complete lines delivered."""
        try:
            st = os.stat(self.path)
        except OSError:
            return 0
        if self._pos is None:  # live mode starts at the end so old runs are not replayed as new events
            self._pos, self._ino = st.st_size, st.st_ino
            return 0
        if self._ino is not None and st.st_ino != self._ino or st.st_size < self._pos:
            self._pos, self._buf = 0, b""
        self._ino = st.st_ino
        if st.st_size == self._pos:
            return 0
        try:
            with open(self.path, "rb") as f:
                f.seek(self._pos)
                data = f.read(8 * 1024 * 1024)
        except OSError:
            return 0
        self._pos += len(data)
        self._buf += data
        *lines, self._buf = self._buf.split(b"\n")
        if len(self._buf) > 1024 * 1024:  # a "line" this long is not a log line
            self._buf = b""
        for ln in lines:
            self.callback(ln.decode("utf-8", "replace"))
        return len(lines)

    def start(self):
        def run():
            while not self._stop.is_set():
                while self.poll_once():
                    pass
                self._stop.wait(self.poll)
        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()


def start_live(gnb_log: str | None, metrics_json: str | None, replay: bool = False, monitor: Monitor | None = None, metrics_ws: tuple[str, int] | None = None) -> tuple[Monitor, list]:
    """Attach tailers to a Monitor. With replay the files are read from their start (to review a finished run)."""
    mon = monitor or Monitor()
    tailers: list[Any] = []
    if gnb_log:
        tailers.append(Tailer(gnb_log, mon.feed_log, from_start=replay))
    if metrics_json:
        tailers.append(Tailer(metrics_json, mon.feed_metrics_line, from_start=replay))
    if metrics_ws:
        from .wsclient import MetricsFeed

        def state(text: str):
            with mon.lock:
                mon.gnb["feed"] = text
        tailers.append(MetricsFeed(metrics_ws[0], metrics_ws[1], mon.feed_metrics_line, on_state=state))
    for t in tailers:
        t.start()
    return mon, tailers


def replay_files(gnb_log: str | None, metrics_json: str | None, monitor: Monitor | None = None) -> Monitor:
    """Feed whole files through a Monitor, log first and then the metrics, with no threads (for summaries and CI)."""
    mon = monitor or Monitor()
    for path, feed in ((gnb_log, mon.feed_log), (metrics_json, mon.feed_metrics_line)):
        if path:
            with open(path, encoding="utf-8", errors="replace") as f:
                for line in f:
                    feed(line)
    return mon


def format_summary(snap: dict) -> str:
    g = snap["gnb"]
    out = [f"AMF link: {g['ng_setup']}   F1 link: {g['f1_up']}   log lines: {g['log_lines']}   metrics reports: {g['metrics_reports']}"]
    for u in snap["ues"]:
        m = u["metrics"] or {}
        out.append(f"UE {u['ue']} rnti={u['rnti'] if u['rnti'] is None else hex(u['rnti'])} state={u['state']} pdu_session={u['pdu_session']} "
                   f"snr={m.get('snr')} rsrp={m.get('rsrp')} cqi={m.get('cqi')} dl_bler={m.get('dl_bler')} ul_bler={m.get('ul_bler')} "
                   f"dl={m.get('dl_brate')} bit/s ul={m.get('ul_brate')} bit/s")
    if not snap["ues"]:
        out.append("No UE seen.")
    active = [a for a in snap["alerts"] if a["active"]]
    out.append(f"Alerts ({len(active)} active):" if active else "No active alerts.")
    out += [f"  [{a['severity']}] {a['title']}: {a['detail']}" for a in active]
    return "\n".join(out)
