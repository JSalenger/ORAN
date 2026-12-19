"use strict";
// Shell: routing, the overview page and the generic panel page. Panels only send data; everything is drawn here.
const LEVEL_TEXT = {ok: "Healthy", warn: "Needs a look", fail: "Broken", info: "Info", unknown: "No data yet"};
const BANNER = {
  ok: "Everything that is reporting is healthy",
  warn: "Something needs a look",
  fail: "Something is broken",
  unknown: "No data yet. Run the tools listed under each area to fill this in",
};
const lvTag = lv => el("span", {class: "tag " + lv}, LEVEL_TEXT[lv] || lv);
let timer = null;

function ago(iso) {
  if (!iso) return "never";
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (isNaN(s)) return iso;
  if (s < 90) return "just now";
  if (s < 5400) return Math.round(s / 60) + " min ago";
  if (s < 129600) return Math.round(s / 3600) + " h ago";
  return Math.round(s / 86400) + " days ago";
}

async function overviewPage(page) {
  const d = await api("/api/overview");
  $("root").textContent = d.root;
  const byId = Object.fromEntries(d.panels.map(p => [p.id, p]));
  const reporting = d.areas.filter(a => a.level !== "unknown").length;
  const frag = el("div", {class: "wrap"});
  frag.append(el("div", {class: "banner " + d.overall}, el("div", {class: "big"}, LEVEL_TEXT[d.overall] || d.overall),
    el("div", {}, el("strong", {}, BANNER[d.overall]), el("p", {}, `${reporting} of ${d.areas.length} areas have data. ${d.counts.fail} broken, ${d.counts.warn} to look at, ${d.counts.unknown} panels waiting for data. Refreshed ${ago(d.generated_at)}.`))));
  if (d.attention.length) {
    frag.append(el("h2", {}, "Needs attention"));
    for (const a of d.attention) frag.append(el("div", {class: "card attn " + a.level}, el("div", {class: "row"}, lvTag(a.level), el("a", {href: "#/panel/" + a.panel}, a.title), el("span", {class: "mut"}, "in " + d.areas.find(x => x.id === a.area).title)),
      el("p", {}, a.summary), a.hint ? el("p", {class: "mut"}, "Next: " + a.hint) : null));
  }
  frag.append(el("h2", {}, "Setup"));
  const grid = el("div", {class: "grid"});
  for (const a of d.areas) {
    const card = el("div", {class: "card area " + a.level}, el("h2", {}, a.title, lvTag(a.level)));
    if (!a.panels.length || a.level === "unknown") card.append(el("p", {class: "mut"}, a.panels.length ? "" : "No panel for this area yet. ", a.fill));
    for (const id of a.panels) {
      const p = byId[id], st = p.status;
      card.append(el("div", {class: "pl"}, el("div", {class: "t"}, el("span", {class: st.level}, el("span", {class: "dot"})), el("a", {href: "#/panel/" + id}, p.title), el("span", {class: "age"}, p.updated ? "data " + ago(p.updated) : "")),
        el("div", {class: "s"}, st.summary)));
    }
    grid.append(card);
  }
  frag.append(grid);
  if (d.plugin_errors.length) frag.append(el("div", {class: "card attn warn"}, el("h2", {}, "Plugin problems"), el("p", {class: "mut"}, "These panel files were skipped. The rest of the dashboard works."), d.plugin_errors.map(e => el("pre", {}, e))));
  frag.append(el("p", {class: "foot"}, "Add a data source with a *.panel.json file or a Python panel. See docs/dashboard-plugins.md. This page refreshes every 30 seconds."));
  page.replaceChildren(frag);
}

function cell(c) {
  if (c && typeof c === "object") {
    // href is optional and only http(s) or in-dashboard (#/...) links are followed; anything else renders as plain text.
    const ok = typeof c.href === "string" && /^(https?:\/\/|#\/)/i.test(c.href);
    const inner = el("span", {class: c.level ? "tag " + c.level : ""}, c.text);
    return ok ? el("a", Object.assign({href: c.href}, c.href[0] === "#" ? {} : {target: "_blank", rel: "noopener noreferrer"}), inner) : inner;
  }
  return c == null ? "" : String(c);
}

function widget(w) {
  switch (w.type) {
    case "text": return el("p", {}, w.text);
    case "stat": return el("div", {class: "stat"}, el("b", {class: w.level || ""}, w.value ?? "-", w.unit && w.value != null ? " " + w.unit : ""), el("span", {}, w.label));
    case "kv": return el("div", {class: "card"}, w.title ? el("h2", {}, w.title) : null, table([{t: "Item"}, {t: "Value"}], (w.items || []).map(([k, v]) => el("tr", {}, el("td", {}, k), el("td", {}, cell(v))))));
    case "table": return el("div", {class: "card"}, w.title ? el("h2", {}, w.title) : null, table((w.columns || []).map(t => ({t})), (w.rows || []).map(r => el("tr", {}, r.map(c => el("td", {}, cell(c)))))));
    case "list": return el("div", {class: "card"}, w.title ? el("h2", {}, w.title) : null, el("ul", {class: "items"}, (w.items || []).map(i => el("li", {}, el("code", {}, i)))));
    case "series": return el("div", {class: "card"}, trendChart((w.points || []).map(p => ({time: p.t, v: p.v})), "v", w.title || "Trend", x => x + (w.unit || "")));
    case "image": return el("div", {class: "card"}, w.title ? el("h2", {}, w.title) : null, el("img", {src: w.src, alt: w.alt || "", style: "max-width:100%;height:auto"}));
  }
  return el("p", {class: "mut"}, "Unknown widget " + w.type);
}

async function panelPage(page, id) {
  const p = await api("/api/panel?id=" + encodeURIComponent(id));
  const frag = el("div", {class: "wrap"}, el("p", {}, el("a", {href: "#/"}, "Overview"), " / ", p.title),
    el("div", {class: "card"}, el("h2", {}, p.title, " ", lvTag(p.status.level)), p.description ? el("p", {class: "mut"}, p.description) : null, el("p", {}, p.status.summary),
      p.status.hint ? el("p", {class: "mut"}, "Next: " + p.status.hint) : null,
      el("p", {class: "age"}, `${p.runs} matching run(s). Newest: ${p.run_id || "none"} ${p.updated ? "(" + ago(p.updated) + ")" : ""}`),
      p.status.metrics.length ? el("div", {class: "stats"}, p.status.metrics.map(m => widget({type: "stat", label: m.label, value: m.value, unit: m.unit}))) : null,
      p.error ? el("pre", {}, p.error) : null));
  for (const w of p.widgets || []) frag.append(widget(w));
  page.replaceChildren(frag);
}

async function route() {
  clearTimeout(timer);
  const page = $("page"), h = location.hash || "#/";
  $("nav-home").setAttribute("aria-current", h === "#/" || h.startsWith("#/panel/") ? "page" : "false");
  $("nav-runs").setAttribute("aria-current", h.startsWith("#/runs") ? "page" : "false");
  $("nav-hardware").setAttribute("aria-current", h === "#/hardware" ? "page" : "false");
  $("nav-tests").setAttribute("aria-current", h === "#/tests" ? "page" : "false");
  try {
    const rm = h.match(/^#\/runs(?:\/(.+))?$/);
    if (rm) return window.RunsPage.mount(page, rm[1] && decodeURIComponent(rm[1]));
    if (h === "#/hardware") return await window.HistoryPages.hardware(page);
    if (h === "#/tests") return await window.HistoryPages.tests(page);
    const m = h.match(/^#\/panel\/([\w\-]+)$/);
    if (m) return await panelPage(page, m[1]);
    await overviewPage(page);
    timer = setTimeout(route, 30000);
  } catch (e) {
    page.replaceChildren(el("div", {class: "wrap"}, el("div", {class: "card attn fail"}, "Could not load this page: " + e.message, " ", el("a", {href: "#/"}, "Back to overview"))));
  }
}
window.addEventListener("hashchange", route);
route();
