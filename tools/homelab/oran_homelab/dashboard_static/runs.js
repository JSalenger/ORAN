"use strict";
// Runs page: browse the raw JSON runs, compare two of the same kind. (The original dashboard, now one page of several.)
(function () {
const KIND = {spec_coverage: "Spec coverage", failure_register: "Failure register", doctor: "Doctor", bench_test: "Bench tests", attach_ladder: "Attach ladder"};
let RUNS = [], current = null;
async function renderRuns() {
  const d = await api("/api/runs"); RUNS = d.runs; 
  const box = $("runs"); box.replaceChildren();
  if (!RUNS.length) box.append(el("p", {class: "mut"}, "No recognised JSON files yet. Write one with `trace --json`, `doctor --json`, `spec_coverage scan --json` or `oran-soak --json` into this folder, then reload."));
  for (const k of Object.keys(KIND)) {
    const rs = RUNS.filter(r => r.kind === k).reverse(); if (!rs.length) continue;
    box.append(el("h3", {}, KIND[k]));
    for (const r of rs) box.append(el("button", {class: "run", "aria-pressed": String(current === r.id), on: {click: () => show(r.id)}}, r.id, el("small", {}, when(r.time) + (r.label ? " · " + r.label : "") + " · " + headlineText(r))));
  }
  for (const id of ["ca", "cb"]) {
    const sel = $(id); sel.replaceChildren(...RUNS.map(r => el("option", {value: r.id}, `${r.id} (${KIND[r.kind]})`)));
  }
  if (RUNS.length >= 2) { $("ca").selectedIndex = RUNS.length - 2; $("cb").selectedIndex = RUNS.length - 1; }
  if (!current) runsHome();
}
function headlineText(r) {
  const h = r.headline;
  if (r.kind === "spec_coverage") return `${h.message_implemented_pct ?? "-"}% messages implemented`;
  if (r.kind === "bench_test") return `${h.phone_model}: ${h.result}`;
  if (r.kind === "attach_ladder") return `${h.ues} UE(s): ${h.complete} complete, ${h.failed} failed`;
  if (r.kind === "doctor") return `${h.pass} pass, ${h.warn} warn, ${h.fail} fail`;
  return h.complete ? "full attach" : (h.stopped_before ? "stopped before " + h.stopped_before : "no stage data") + `, ${h.failures} failures`;
}

async function runsHome() {
  current = null; const v = $("view"); v.replaceChildren(el("div", {class: "card"}, el("h2", {}, "Overview"), el("p", {class: "mut"}, "Pick a run on the left, or compare two of the same kind.")));
  for (const [k, key, title, fmt] of [["spec_coverage", "message_implemented_pct", "Spec messages implemented over time", x => x + "%"], ["failure_register", "stages_reached", "Attach stages reached over time", x => String(x)], ["failure_register", "failures", "Recorded failures over time", x => String(x)], ["doctor", "fail", "Doctor failures over time", x => String(x)]]) {
    if (!RUNS.some(r => r.kind === k)) continue;
    const t = await api("/api/trend?kind=" + k); v.append(el("div", {class: "card"}, trendChart(t.points, key, title, fmt)));
  }
}

async function show(id) {
  current = id; const d = await api("/api/run?id=" + encodeURIComponent(id)), v = $("view");
  v.replaceChildren(el("div", {class: "card"}, el("h2", {}, id), el("button", {on: {click: () => { current = null; renderRuns(); runsHome(); }}}, "Back to overview")));
  const draw = {spec_coverage: drawSpec, failure_register: drawRegister, doctor: drawDoctor, bench_test: drawBench, attach_ladder: drawLadder}[d.kind]; v.append(draw(d));
  document.querySelectorAll(".run").forEach(b => b.setAttribute("aria-pressed", String(b.firstChild.textContent === id)));
}

function drawSpec(d) {
  const s = d.source || {}, f = el("div", {});
  f.append(el("div", {class: "card"}, el("h2", {}, "Coverage by protocol"), el("p", {class: "mut"}, `Scanned ${s.branch || "?"} @ ${(s.commit || "").slice(0, 10)} ${s.subject ? "(" + s.subject + ")" : ""}. Name-based heuristic: it shows where to look, bench testing is the proof.`),
    table([{t: "Protocol"}, {t: "Kind"}, {t: "Items", n: 1}, {t: "Implemented"}, {t: "Packed, unused", n: 1}, {t: "Missing", n: 1}],
      d.rows.map(r => el("tr", {}, el("td", {}, r.protocol), el("td", {}, r.kind), el("td", {class: "n"}, r.total), el("td", {}, pctBar(r.implemented_pct)), el("td", {class: "n"}, r.counts.packed_unused || 0), el("td", {class: "n"}, r.counts.missing || 0))))));
  const protos = [...new Set(d.gaps.map(g => g.protocol))], sel = el("select", {"aria-label": "Protocol filter"}, el("option", {value: ""}, "All protocols"), protos.map(p => el("option", {value: p}, p)));
  const body = el("div", {}), draw = () => { body.replaceChildren(table([{t: "Protocol"}, {t: "Kind"}, {t: "Group"}, {t: "Name"}, {t: "Status"}], d.gaps.filter(g => !sel.value || g.protocol === sel.value).map(g => el("tr", {}, el("td", {}, g.protocol), el("td", {}, g.kind), el("td", {}, g.group), el("td", {}, el("code", {}, g.name), g.note ? el("pre", {}, g.note) : null), el("td", {}, tag(g.status)))))); };
  sel.addEventListener("change", draw); draw();
  f.append(el("div", {class: "card"}, el("h2", {}, `Features to add (${d.gaps.length})`), sel, body));
  return f;
}

function drawRegister(d) {
  const f = el("div", {}), h = d.headline;
  f.append(el("div", {class: "card"}, el("h2", {}, "Attach stages"), el("p", {}, h.complete ? tag("PASS") : tag("FAIL"), " ", h.complete ? "Full attach with a PDU session." : `Stopped before: ${d.stopped_before || "unknown"}`), d.hint && !h.complete ? el("p", {class: "mut"}, d.hint) : null,
    table([{t: "Stage"}, {t: "Reached"}], d.stages.map(s => el("tr", {}, el("td", {}, s.title), el("td", {}, tag(s.reached ? "PASS" : "FAIL")))))));
  f.append(el("div", {class: "card"}, el("h2", {}, "Failures by signature"), table([{t: "Signature"}, {t: "Count", n: 1}, {t: "Example log line and hint"}],
    d.signatures.map(s => el("tr", {}, el("td", {}, el("code", {}, s.id)), el("td", {class: "n"}, s.count), el("td", {}, el("pre", {}, s.example), s.hint))))));
  if (d.failures.length) f.append(el("div", {class: "card"}, el("h2", {}, "Soak failures"), table([{t: "Kind"}, {t: "Component"}, {t: "Count", n: 1}, {t: "Detail"}], d.failures.map(x => el("tr", {}, el("td", {}, x.kind), el("td", {}, x.component), el("td", {class: "n"}, x.count || 1), el("td", {}, el("pre", {}, x.detail)))))));
  if (d.soak) f.append(el("div", {class: "card"}, el("h2", {}, "Soak summary"), table([{t: "Metric"}, {t: "Value", n: 1}], Object.entries(d.soak).map(([k, v]) => el("tr", {}, el("td", {}, k), el("td", {class: "n"}, v ?? "-"))))));
  if (d.spec_gaps.length) f.append(el("div", {class: "card"}, el("h2", {}, `Possible unsupported spec features (${d.spec_gaps.length})`), d.spec_gaps.map(g => el("pre", {}, g))));
  return f;
}

function drawBench(d) {
  return el("div", {class: "card"}, el("h2", {}, d.phone_model), el("p", {}, tag(d.result === "pass" ? "PASS" : d.result === "fail" ? "FAIL" : "WARN"), " ", d.result), d.commit ? el("p", {}, "gNB commit ", el("code", {}, d.commit)) : null, d.band ? el("p", {}, "Band: " + d.band) : null, el("pre", {}, d.notes || "No notes."));
}

function drawLadder(d) {
  const f = el("div", {}), s = d.summary || {};
  f.append(el("div", {class: "card"}, el("h2", {}, "Attach ladder"), el("p", {}, s.failed ? tag("FAIL") : tag("PASS"), ` ${s.ues} UE(s), ${s.complete} complete, ${s.failed} failed. NG Setup ${s.ng_setup_ok ? "ok" : "not seen"}.`),
    d.setup_failures.map(x => el("p", {}, tag("FAIL"), " ", x.message, ": ", x.why)),
    el("p", {class: "mut"}, `Pcaps: ${(d.sources.pcaps || []).map(p => p.file + " (" + p.packets + ")").join(", ") || "none"}. gNB log: ${d.sources.gnb_log ? "yes" : "no"}. Dashed arrows have an assumed direction.`)));
  for (const u of d.ues) {
    f.append(el("div", {class: "card"}, el("h2", {}, u.name, " ", tag(u.outcome === "complete" ? "PASS" : "FAIL")),
      u.why.map(w => el("p", {}, w)), u.evidence.map(x => el("pre", {}, x)),
      el("img", {src: `/api/ladder.svg?id=${encodeURIComponent(current)}&ue=${u.index}`, alt: `Message ladder for ${u.name}`, style: "max-width:100%;height:auto"})));
  }
  return f;
}

function drawDoctor(d) {
  return el("div", {class: "card"}, el("h2", {}, "Checks"), table([{t: "Status"}, {t: "Check"}, {t: "Message and fix"}], d.results.map(r => el("tr", {}, el("td", {}, tag(r.status)), el("td", {}, r.name), el("td", {}, r.msg, r.fix && (r.status === "FAIL" || r.status === "WARN") ? el("pre", {}, "fix: " + r.fix) : null)))));
}

async function compare() {
  $("cmsg").textContent = "";
  try {
    const d = await api(`/api/diff?a=${encodeURIComponent($("ca").value)}&b=${encodeURIComponent($("cb").value)}`), v = $("view");
    current = null; v.replaceChildren(el("div", {class: "card"}, el("h2", {}, `${d.a} → ${d.b}`), el("p", {class: "mut"}, "Green is better, red is worse.")));
    v.append(drawDiff(d));
  } catch (e) { $("cmsg").textContent = e.message; }
}
function change(from, to, betterWhenHigher) { const up = to > from; return el("span", {class: (up === betterWhenHigher) ? "good" : "badc"}, `${from} → ${to}`); }
function drawDiff(d) {
  const f = el("div", {});
  if (d.kind === "spec_coverage") {
    f.append(el("div", {class: "card"}, el("h2", {}, "Implemented % by protocol"), table([{t: "Protocol"}, {t: "Kind"}, {t: "Before", n: 1}, {t: "After", n: 1}, {t: "Change", n: 1}], d.rows.map(r => el("tr", {}, el("td", {}, r.protocol), el("td", {}, r.kind), el("td", {class: "n"}, r.before ?? "-"), el("td", {class: "n"}, r.after ?? "-"), el("td", {class: "n " + (r.delta > 0 ? "good" : r.delta < 0 ? "badc" : "")}, r.delta == null ? "-" : (r.delta > 0 ? "+" : "") + r.delta))))));
    f.append(el("div", {class: "card"}, el("h2", {}, `Status changes (${d.status_changes.length})`), table([{t: "Item"}, {t: "From"}, {t: "To"}], d.status_changes.map(c => el("tr", {}, el("td", {}, el("code", {}, c.protocol + " " + c.name)), el("td", {}, tag(c.from)), el("td", {}, tag(c.to)))))));
    f.append(el("div", {class: "card"}, el("h2", {}, `New items ${d.added.length}, removed ${d.removed.length}`), d.added.slice(0, 50).map(a => el("div", {}, "+ ", el("code", {}, a.name), " ", tag(a.status))), d.removed.slice(0, 50).map(a => el("div", {}, "- ", el("code", {}, a.name)))));
  } else if (d.kind === "doctor") {
    f.append(el("div", {class: "card"}, el("h2", {}, "Check changes"), table([{t: "Check"}, {t: "From"}, {t: "To"}, {t: "Message"}], [...d.changed.map(c => el("tr", {}, el("td", {}, c.name), el("td", {}, tag(c.from)), el("td", {}, tag(c.to)), el("td", {}, c.msg))), ...d.added.map(c => el("tr", {}, el("td", {}, c.name + " (new)"), el("td", {}, "-"), el("td", {}, tag(c.status)), el("td", {}, c.msg))), ...d.removed.map(c => el("tr", {}, el("td", {}, c.name + " (gone)"), el("td", {}, tag(c.status)), el("td", {}, "-"), el("td", {})))])));
  } else {
    f.append(el("div", {class: "card"}, el("h2", {}, "Attach progress"), el("p", {}, "Stopped before: ", String(d.stopped_before.from ?? "nothing (complete)"), " → ", String(d.stopped_before.to ?? "nothing (complete)")), table([{t: "Stage"}, {t: "Before"}, {t: "After"}], d.stage_changes.map(s => el("tr", {}, el("td", {}, s.title), el("td", {}, tag(s.from ? "PASS" : "FAIL")), el("td", {}, tag(s.to ? "PASS" : "FAIL")))))));
    f.append(el("div", {class: "card"}, el("h2", {}, "Signature counts"), table([{t: "Signature"}, {t: "Count change", n: 1}, {t: "Example"}], d.signature_changes.map(s => el("tr", {}, el("td", {}, el("code", {}, s.id)), el("td", {class: "n"}, change(s.from, s.to, false)), el("td", {}, el("pre", {}, s.example)))))));
    const fl = (title, arr) => el("div", {class: "card"}, el("h2", {}, `${title} (${arr.length})`), table([{t: "Kind"}, {t: "Component"}, {t: "Count", n: 1}, {t: "Detail"}], arr.map(x => el("tr", {}, el("td", {}, x.kind), el("td", {}, x.component), el("td", {class: "n"}, x.from != null ? change(x.from, x.count, false) : x.count), el("td", {}, el("pre", {}, x.detail))))));
    f.append(fl("New failures", d.failures_new), fl("Resolved failures", d.failures_resolved), fl("Failures with changed counts", d.failures_count_changed));
    f.append(el("div", {class: "card"}, el("h2", {}, `Possible spec gaps: ${d.spec_gaps_new.length} new, ${d.spec_gaps_resolved.length} gone`), d.spec_gaps_new.map(g => el("pre", {}, "+ " + g)), d.spec_gaps_resolved.map(g => el("pre", {}, "- " + g))));
  }
  return f;
}

window.RunsPage = {
  mount(page, openId) {
    RUNS = []; current = null;
    page.replaceChildren(el("main", {class: "runs"},
      el("aside", {}, el("div", {class: "card"}, el("h2", {}, "Runs"), el("div", {id: "runs"})),
        el("div", {class: "card"}, el("h2", {}, "Compare two runs"), el("div", {class: "row"}, el("select", {id: "ca", "aria-label": "Older run"}), " to ", el("select", {id: "cb", "aria-label": "Newer run"})),
          el("p", {class: "row"}, el("button", {id: "cgo"}, "Compare")), el("p", {class: "mut", id: "cmsg"}))),
      el("section", {id: "view", "aria-live": "polite"})));
    $("cgo").addEventListener("click", compare);
    renderRuns().then(() => openId && show(openId)).catch(e => { $("view").textContent = "Could not load runs: " + e.message; });
  }
};
})();
