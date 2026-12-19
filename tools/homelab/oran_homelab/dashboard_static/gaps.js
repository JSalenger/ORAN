"use strict";
const $ = id => document.getElementById(id);
function el(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) { if (k === "class") e.className = v; else if (k === "on") for (const [ev, f] of Object.entries(v)) e.addEventListener(ev, f); else e.setAttribute(k, v); }
  for (const k of kids.flat()) if (k != null) e.append(k.nodeType ? k : document.createTextNode(String(k)));
  return e;
}
let M = null, TR = [], tier = "", stamp = null;
const TIER_CLS = {blocker: "k0", homelab: "k1", lab: "k2", later: "k3", niche: "k4"};
const api = async p => { const r = await fetch(p); if (!r.ok) throw new Error(r.statusText); return r.json(); };

function chart(points) {
  const ns = "http://www.w3.org/2000/svg", W = 640, H = 170, P = 30, s = document.createElementNS(ns, "svg");
  s.setAttribute("viewBox", `0 0 ${W} ${H}`); s.setAttribute("width", "100%"); s.setAttribute("role", "img"); s.setAttribute("aria-label", "Open gap items per tier, per scan");
  const mk = (n, a, t) => { const e = document.createElementNS(ns, n); for (const k in a) e.setAttribute(k, a[k]); if (t != null) e.textContent = t; s.append(e); return e; };
  const tiers = M.tiers.map(t => t.id), hi = Math.max(1, ...points.flatMap(p => tiers.map(t => p.tiers[t])));
  const x = i => P + (points.length < 2 ? (W - 2 * P) / 2 : i * (W - 2 * P) / (points.length - 1)), y = v => H - P - v / hi * (H - 2 * P);
  mk("line", {x1: P, x2: W - P, y1: H - P, y2: H - P, stroke: "currentColor", opacity: .25});
  mk("text", {x: 2, y: 12}, String(hi)); mk("text", {x: 2, y: H - P}, "0");
  tiers.forEach((t, ti) => {
    const col = `var(--c${ti})`;
    mk("polyline", {points: points.map((p, i) => `${x(i)},${y(p.tiers[t])}`).join(" "), fill: "none", stroke: col, "stroke-width": 2});
    points.forEach((p, i) => { const c = mk("circle", {cx: x(i), cy: y(p.tiers[t]), r: 3, fill: col}); c.append(Object.assign(document.createElementNS(ns, "title"), {textContent: `${t}: ${p.tiers[t]} open (${p.time})`})); });
  });
  mk("text", {x: P, y: H - 10}, new Date(points[0].time).toLocaleDateString()); mk("text", {x: W - P, y: H - 10, "text-anchor": "end"}, new Date(points[points.length - 1].time).toLocaleDateString());
  const legend = el("div", {class: "row"}, tiers.map((t, i) => el("span", {class: "k" + i}, "● " + t)));
  return el("div", {}, s, legend);
}

function drawTrend() {
  const b = $("trend"); b.replaceChildren();
  if (!TR.length) { b.append(el("p", {class: "mut"}, "No spec scans yet. Each new scan JSON in the runs folder adds a point.")); return; }
  const last = TR[TR.length - 1], prev = TR.length > 1 ? TR[TR.length - 2] : null;
  b.append(chart(TR), el("p", {class: "mut"}, "Counts spec scan gaps only. Items from revisit.md, the failure register and the doctor are in the totals above but have no scan history."));
  if (TR.length < 2) b.append(el("p", {class: "mut"}, "One scan so far. The trend appears after the next one."));
  const protos = [...new Set(TR.flatMap(p => Object.keys(p.protocols)))];
  b.append(el("table", {}, el("thead", {}, el("tr", {}, ["Protocol", "Open gap items", "Since previous scan"].map(h => el("th", {}, h)))),
    el("tbody", {}, protos.map(p => { const n = last.protocols[p] || 0, d = prev ? n - (prev.protocols[p] || 0) : null;
      return el("tr", {}, el("td", {}, p), el("td", {class: "n"}, n), el("td", {class: "n " + (d < 0 ? "k2" : d > 0 ? "k0" : "")}, d == null ? "-" : (d > 0 ? "+" : "") + d)); }))));
}

function drawTiers() {
  const b = $("tiers"); b.replaceChildren();
  M.tiers.forEach((t, i) => b.append(el("button", {class: "card tier k" + i, "aria-pressed": String(tier === t.id), on: {click: () => { tier = tier === t.id ? "" : t.id; drawTiers(); drawList(); }}},
    el("b", {}, M.tier_counts[t.id].items), t.id, el("small", {style: "display:block"}, t.title))));
}

function drawList() {
  const proto = $("proto").value, src = $("srcsel").value, q = $("q").value.toLowerCase();
  const its = M.items.filter(i => (!tier || i.tier === tier) && (!proto || i.protocol === proto) && (!src || i.source === src) && (!q || (i.title + " " + (i.samples || []).join(" ")).toLowerCase().includes(q)));
  $("count").textContent = `${its.length} of ${M.items.length}` + (its.length > 300 ? " (showing the first 300)" : "");
  const rows = its.slice(0, 300).map(i => el("tr", {}, el("td", {}, el("span", {class: "t " + TIER_CLS[i.tier]}, i.tier)), el("td", {}, i.protocol),
    el("td", {}, i.title, i.kind === "ie" ? el("span", {class: "mut"}, ` (${i.size} fields)`) : null,
      i.why ? el("div", {class: "mut"}, i.why) : null,
      i.samples && i.samples.length ? el("div", {class: "mut"}, el("code", {}, i.samples.slice(0, 4).join(", "))) : null,
      i.detail ? el("div", {class: "mut"}, i.detail.slice(0, 220)) : null),
    el("td", {}, el("a", {href: i.issue.url, target: "_blank", rel: "noopener noreferrer"}, i.issue.state === "linked" ? "issue" : "open an issue"))));
  $("list").replaceChildren(el("table", {}, el("thead", {}, el("tr", {}, ["Tier", "Area", "Gap", "Issue"].map(h => el("th", {}, h)))), el("tbody", {}, rows.length ? rows : el("tr", {}, el("td", {colspan: 4, class: "mut"}, "Nothing matches.")))));
}

async function load() {
  [M, TR] = await Promise.all([api("/api/gaps"), api("/api/gaps/trend").then(r => r.points)]);
  const keep = [$("proto").value, $("srcsel").value];
  const protos = [...new Set(M.items.map(i => i.protocol))], srcs = [...new Set(M.items.map(i => i.source))];
  $("proto").replaceChildren(el("option", {value: ""}, "All areas"), protos.map(p => el("option", {value: p}, p)));
  $("srcsel").replaceChildren(el("option", {value: ""}, "All sources"), srcs.map(p => el("option", {value: p}, p)));
  $("proto").value = protos.includes(keep[0]) ? keep[0] : ""; $("srcsel").value = srcs.includes(keep[1]) ? keep[1] : "";
  const s = M.sources;
  $("src").textContent = "Scan: " + (s.scan ? `${s.scan.id}${s.scan.label ? " (" + s.scan.label + ")" : ""}` : "none yet") + " · revisit.md: " + (s.revisit ? s.revisit.items + " items" : "not found") + " · register: " + (s.register ? s.register.id : "none") + " · doctor: " + (s.doctor ? s.doctor.id : "none");
  $("upd").textContent = "Updated " + new Date().toLocaleTimeString();
  $("foot").textContent = "Tiers come from oran_homelab/catalog/gap_rules.json and the <!-- tier: x --> marks in docs/revisit.md. The scanner is name-based: it shows where to look, bench testing is the proof. This page refreshes itself when a new scan or run lands in the runs folder.";
  drawTiers(); drawTrend(); drawList();
}
async function poll() { try { const s = (await api("/api/stamp")).stamp; if (stamp !== null && s !== stamp) await load(); stamp = s; } catch (e) { /* server restarting */ } }
for (const id of ["proto", "srcsel", "q"]) $(id).addEventListener("input", drawList);
load().then(poll).catch(e => { $("list").textContent = "Could not load: " + e.message; });
setInterval(poll, 15000);
