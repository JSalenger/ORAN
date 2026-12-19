"use strict";
const $ = id => document.getElementById(id);
// Log lines are untrusted: everything goes through textContent.
function el(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) { if (k === "class") e.className = v; else e.setAttribute(k, v); }
  for (const k of kids.flat()) if (k != null) e.append(k.nodeType ? k : document.createTextNode(String(k)));
  return e;
}
const STEPS = ["rrc_connecting", "rrc_connected", "registering", "securing", "context_ready", "connected"];
const STATE_TEXT = {rrc_connecting: "RRC connecting", rrc_connected: "RRC connected", registering: "Registering", securing: "Security", context_ready: "Registered", connected: "Data ready", releasing: "Releasing", released: "Released", unknown: "Unknown"};
const fmt = (v, d = 1, unit = "") => v == null ? "-" : (typeof v === "number" ? v.toFixed(d) : v) + unit;
function rate(bps) { if (bps == null) return "-"; if (bps >= 1e6) return (bps / 1e6).toFixed(2) + " Mbit/s"; if (bps >= 1e3) return (bps / 1e3).toFixed(1) + " kbit/s"; return Math.round(bps) + " bit/s"; }
function spark(vals) {
  const v = vals.filter(x => x != null); if (v.length < 2) return el("span", {class: "mut"}, "");
  const w = 90, h = 22, max = Math.max(...v, 1e-9), min = Math.min(...v, 0);
  const pts = v.map((x, i) => `${i ? "L" : "M"}${(i * w / (v.length - 1)).toFixed(1)},${(h - 2 - (x - min) / (max - min || 1) * (h - 4)).toFixed(1)}`).join("");
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"); s.setAttribute("width", w); s.setAttribute("height", h);
  const p = document.createElementNS("http://www.w3.org/2000/svg", "path"); p.setAttribute("d", pts); s.append(p); return s;
}
function cls(v, warn, bad, lowerIsWorse) { if (v == null) return ""; const w = lowerIsWorse ? v < warn : v > warn, b = lowerIsWorse ? v <= bad : v > bad; return b ? "bad" : w ? "warn" : ""; }
function table(heads, rows, empty) {
  return el("table", {}, el("thead", {}, el("tr", {}, heads.map(h => el("th", {class: h.n ? "n" : ""}, h.t)))), el("tbody", {}, rows.length ? rows : el("tr", {}, el("td", {colspan: heads.length, class: "mut"}, empty))));
}
const EVENTS = []; let seq = 0, firstLoad = true;
function draw(d) {
  const g = d.gnb, active = d.alerts.filter(a => a.active);
  const stat = (label, val, c) => el("div", {class: "stat"}, el("b", {class: c || ""}, val), el("span", {}, label));
  $("strip").replaceChildren(
    stat("AMF link (NG Setup)", g.ng_setup === true ? "up" : g.ng_setup === false ? "DOWN" : "unknown", g.ng_setup === true ? "ok" : g.ng_setup === false ? "bad" : "mut"),
    stat("F1 link (DU to CU)", g.f1_up === true ? "up" : g.f1_up === false ? "DOWN" : "unknown", g.f1_up === true ? "ok" : g.f1_up === false ? "bad" : "mut"),
    stat("UEs with data ready", d.totals.connected, ""), stat("Downlink total", rate(d.totals.dl_brate)), stat("Uplink total", rate(d.totals.ul_brate)),
    stat("Active alerts", active.length, active.some(a => a.severity === "bad") ? "bad" : active.length ? "warn" : "ok"),
    stat("Last log line", g.log_age_s == null ? "none yet" : fmt(g.log_age_s, 0, " s ago"), g.log_age_s > 30 ? "warn" : ""),
    stat("Last metrics report", g.metrics_age_s == null ? "none yet" : fmt(g.metrics_age_s, 0, " s ago"), g.metrics_age_s == null ? "mut" : g.metrics_age_s > 5 ? "warn" : ""));
  $("alerts").replaceChildren(table([{t: "Severity"}, {t: "What"}, {t: "Detail"}, {t: "Seen", n: 1}, {t: "Last"}],
    d.alerts.map(a => el("tr", {class: a.active ? "" : "mut"}, el("td", {}, el("span", {class: "tag " + (a.active ? a.severity : "info")}, a.active ? a.severity : "cleared")), el("td", {}, a.title), el("td", {}, a.detail), el("td", {class: "n"}, a.count), el("td", {}, a.last_ts || ""))),
    "No alerts. If the gNB is running, everything watched is inside its thresholds."));
  $("ues").replaceChildren(table([{t: "UE"}, {t: "RNTI"}, {t: "State"}, {t: "Attach"}, {t: "SNR dB", n: 1}, {t: "RSRP dB", n: 1}, {t: "CQI", n: 1}, {t: "DL BLER %", n: 1}, {t: "UL BLER %", n: 1}, {t: "DL"}, {t: "UL"}],
    d.ues.map(u => { const m = u.metrics || {}, at = STEPS.indexOf(u.state);
      return el("tr", {}, el("td", {}, u.ue), el("td", {}, u.rnti == null ? "-" : "0x" + u.rnti.toString(16)),
        el("td", {}, el("span", {class: "tag " + u.state}, STATE_TEXT[u.state] || u.state), " ", el("span", {class: "mut"}, Math.round(u.age_s) + " s")),
        el("td", {}, el("span", {class: "steps", title: "RRC, RRC done, registration, security, context, PDU session"}, STEPS.map((s, i) => el("i", {class: i <= at ? "on" : ""})))),
        el("td", {class: "n " + cls(m.snr, 5, 0, true)}, fmt(m.snr)), el("td", {class: "n " + cls(m.rsrp, -70, -90, true)}, fmt(m.rsrp)), el("td", {class: "n " + cls(m.cqi, 4, 1, true)}, fmt(m.cqi, 0)),
        el("td", {class: "n " + cls(m.dl_bler, 10, 30)}, fmt(m.dl_bler)), el("td", {class: "n " + cls(m.ul_bler, 10, 30)}, fmt(m.ul_bler)),
        el("td", {}, rate(m.dl_brate), " ", spark(u.hist.dl_brate)), el("td", {}, rate(m.ul_brate), " ", spark(u.hist.ul_brate)));
    }), "No UE seen yet. Switch a phone on, or start srsUE."));
  $("cells").replaceChildren(table([{t: "PCI"}, {t: "PRACH", n: 1}, {t: "Msg3 ok", n: 1}, {t: "Msg3 fail", n: 1}, {t: "Msg3 DTX", n: 1}, {t: "Sched errors", n: 1}, {t: "Failed PDCCH DL/UL", n: 1}, {t: "Avg latency us", n: 1}],
    d.cells.map(c => el("tr", {}, el("td", {}, c.pci), el("td", {class: "n"}, fmt(c.total_prach_preambles, 0)), el("td", {class: "n"}, fmt(c.msg3_nof_ok, 0)), el("td", {class: "n"}, fmt(c.msg3_nof_nok, 0)), el("td", {class: "n"}, fmt(c.msg3_nof_dtx, 0)),
      el("td", {class: "n"}, fmt(c.error_indication_count, 0)), el("td", {class: "n"}, `${fmt(c.failed_dl_pdcch, 0)} / ${fmt(c.failed_ul_pdcch, 0)}`), el("td", {class: "n"}, fmt(c.average_latency, 0)))),
    "No cell metrics yet" + (d.gnb.feed ? " (metrics feed: " + d.gnb.feed + ")" : "") + ". Start the gNB with metrics.enable_json: true, remote_control.enabled: true, and pass --metrics-ws."));
  for (const e of d.events) EVENTS.push(e);
  seq = d.seq; if (EVENTS.length > 400) EVENTS.splice(0, EVENTS.length - 400);
  $("events").replaceChildren(...EVENTS.slice().reverse().map(e => el("div", {class: e.severity === "bad" ? "bad" : e.severity === "warn" ? "warn" : ""}, (e.ts || "").slice(11, 23) + "  " + (e.ue != null ? "ue" + e.ue + "  " : "") + e.text)));
}
async function poll() {
  try { const r = await fetch("/api/live?since=" + seq); if (!r.ok) throw new Error(r.status === 404 ? "live view is off: start with `oran-homelab dashboard --live`" : r.statusText); draw(await r.json()); $("conn").textContent = "live, updating every 1.5 s"; }
  catch (e) { $("conn").textContent = "disconnected: " + e.message; }
  setTimeout(poll, 1500);
}
poll();
