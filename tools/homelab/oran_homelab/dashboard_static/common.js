"use strict";
const $ = id => document.getElementById(id);
// All text goes through textContent: log lines in these files are untrusted.
function el(tag, attrs, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) { if (k === "class") e.className = v; else if (k === "on") for (const [ev, f] of Object.entries(v)) e.addEventListener(ev, f); else e.setAttribute(k, v); }
  for (const k of kids.flat()) if (k != null) e.append(k.nodeType ? k : document.createTextNode(String(k)));
  return e;
}
const tag = s => el("span", {class: "tag " + s}, s);

async function api(path) { const r = await fetch(path); const j = await r.json(); if (!r.ok) throw new Error(j.error || r.statusText); return j; }
function table(heads, rows) {
  return el("table", {}, el("thead", {}, el("tr", {}, heads.map(h => el("th", {class: h.n ? "n" : ""}, h.t)))),
    el("tbody", {}, rows.length ? rows : el("tr", {}, el("td", {colspan: heads.length, class: "mut"}, "Nothing to show."))));
}
function pctBar(p) { return el("span", {}, el("span", {class: "barbg"}, el("span", {class: "bar", style: `width:${Math.max(0, Math.min(100, p || 0)) * 1.4}px`})), " ", p == null ? "-" : p + "%"); }
function when(t) { const d = new Date(t); return isNaN(d) ? t : d.toLocaleString(); }

function trendChart(points, key, title, fmt) {
  const pts = points.filter(p => typeof p[key] === "number");
  if (pts.length < 2) return el("p", {class: "mut"}, `${title}: needs two or more runs to draw a trend.`);
  const W = 520, H = 120, P = 28, vals = pts.map(p => p[key]), lo = Math.min(...vals, 0), hi = Math.max(...vals, 1);
  const x = i => P + i * (W - 2 * P) / (pts.length - 1), y = v => H - P - (v - lo) / (hi - lo || 1) * (H - 2 * P);
  const ns = "http://www.w3.org/2000/svg", s = document.createElementNS(ns, "svg");
  s.setAttribute("viewBox", `0 0 ${W} ${H}`); s.setAttribute("width", "100%"); s.setAttribute("role", "img"); s.setAttribute("aria-label", title);
  const mk = (n, a, t) => { const e = document.createElementNS(ns, n); for (const k in a) e.setAttribute(k, a[k]); if (t != null) e.textContent = t; s.append(e); return e; };
  mk("line", {x1: P, x2: W - P, y1: H - P, y2: H - P, stroke: "currentColor", opacity: .25});
  mk("polyline", {points: pts.map((p, i) => `${x(i)},${y(p[key])}`).join(" "), fill: "none", stroke: "var(--info)", "stroke-width": 2});
  pts.forEach((p, i) => { const c = mk("circle", {cx: x(i), cy: y(p[key]), r: 3.5, fill: "var(--info)"}); c.append(Object.assign(document.createElementNS(ns, "title"), {textContent: `${when(p.time)}: ${fmt(p[key])}`})); });
  mk("text", {x: 2, y: 12}, fmt(hi)); mk("text", {x: 2, y: H - P}, fmt(lo));
  mk("text", {x: P, y: H - 8}, when(pts[0].time)); mk("text", {x: W - P, y: H - 8, "text-anchor": "end"}, when(pts[pts.length - 1].time));
  return el("div", {}, el("h3", {}, title), s);
}

