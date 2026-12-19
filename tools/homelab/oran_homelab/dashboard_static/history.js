"use strict";
// Hardware health and Test history pages (and the bench-test form). Moved here from the earlier standalone dashboard page.
(function () {
let current = null;
function setPanel() {}
function strip(items, label) { const s = el("span", {class: "strip", role: "img", "aria-label": label}); for (const [cls, ch, title, reg] of items) s.append(el("i", {class: cls + (reg ? " reg" : ""), title}, ch)); return s; }
const LETTER = {PASS: "P", WARN: "W", FAIL: "F", INFO: "i"};
const agoShort = t => { const h = (Date.now() - new Date(t)) / 36e5; return isNaN(h) ? t : h < 1 ? "under an hour ago" : h < 48 ? Math.round(h) + " h ago" : Math.round(h / 24) + " days ago"; };
const shortSha = c => c ? c.slice(0, 8) : "unknown";

async function hardware() {
  setPanel("phw"); current = null; const d = await api("/api/hardware"), v = $("view");
  v.replaceChildren();
  if (!d.runs) { v.append(el("div", {class: "card"}, el("h2", {}, "Hardware health"), el("p", {class: "mut"}, "No doctor runs yet. Run `oran-homelab doctor --json ~/.oran-homelab/runs/doctor-1.json` (a cron job or systemd timer every few minutes gives a useful history), then reload."))); return; }
  const stale = (Date.now() - new Date(d.latest.time)) > 7 * 864e5;
  v.append(el("div", {class: "card"}, el("h2", {}, "Hardware and environment health"),
    el("p", {}, `Latest doctor run ${when(d.latest.time)} (${agoShort(d.latest.time)}), ${d.runs} run(s) of history.`), stale ? el("p", {}, tag("WARN"), " This run is more than a week old, so it may not describe the bench now.") : null,
    el("p", {class: "mut"}, "Each strip shows the last results of that check, oldest left. P pass, W warn, F fail, i info. Doctor checks what the host can see; it does not read live B210 underrun or overflow counters."),
    d.groups.map(g => el("span", {class: "row", style: "display:inline-flex;margin-right:14px"}, tag(g.status), g.title))));
  if (d.changes.length) v.append(el("div", {class: "card"}, el("h2", {}, "Changed since the previous run"), table([{t: "Check"}, {t: "From"}, {t: "To"}, {t: "Message"}],
    d.changes.map(c => el("tr", {}, el("td", {}, c.name), el("td", {}, tag(c.from)), el("td", {}, tag(c.to)), el("td", {}, c.worse ? "Worse. " : "Better. ", c.msg))))));
  for (const g of d.groups) v.append(el("div", {class: "card"}, el("h2", {}, tag(g.status), " ", g.title),
    table([{t: "Status"}, {t: "Check"}, {t: "History"}, {t: "Detail"}], g.checks.map(c => el("tr", {}, el("td", {}, tag(c.status)), el("td", {}, c.name, c.flapping ? el("div", {}, tag("WARN"), " flapping") : null),
      el("td", {}, strip(c.history.map(s => [s, LETTER[s] || "?", s]), `${c.name} history: ${c.history.join(", ")}`)),
      el("td", {}, c.msg, c.status !== "PASS" ? el("pre", {}, (c.fix ? "fix: " + c.fix + "\n" : "") + (c.last_pass ? "last passed " + agoShort(c.last_pass) : "never passed in recorded history") + ", this state since " + agoShort(c.same_since)) : null))))));
}

async function tests() {
  setPanel("pts"); current = null; const d = await api("/api/tests"), v = $("view");
  v.replaceChildren(el("div", {class: "card"}, el("h2", {}, "Test history"), el("p", {class: "mut"}, "Boxes are runs, oldest left; a green box passed, a red one failed, an outlined one is flagged as a regression against the run before it. Add `commit` and `suite` to a run's JSON (the tools do this for you) to see which commits a regression happened between.")));
  for (const s of d.suites) {
    const card = el("div", {class: "card"}, el("h2", {}, s.title));
    if (!s.total) { card.append(el("p", {class: "mut"}, "No runs yet. " + ({ci_attach: "The Attach workflow's trace.json (`oran-homelab trace --json`) belongs here.", soak: "`oran-soak --json file.json` writes one.", fuzz: "`python -m oran_soak.fuzz logs/*.log --into file.json` writes one."})[s.id])); v.append(card); continue; }
    card.append(el("p", {}, `${s.passed} of ${s.total} runs passed, ${s.recent_pass_rate}% of the last ${Math.min(10, s.total)}. `, s.latest_regression ? [tag("FAIL"), " Latest run is a regression."] : s.regressions ? `${s.regressions} regression(s) so far.` : "No regressions."));
    card.append(strip(s.runs.slice(-60).map(r => [r.ok ? "ok" : "no", r.ok ? "✓" : "✗", `${when(r.time)}: ${r.text}`, r.regression.length && !r.flaky]), `${s.title}: ${s.passed} of ${s.total} passed`));
    const key = {ci_attach: ["stages_reached", "Attach stages reached", String], soak: ["attach_success_rate", "Soak attach success", x => Math.round(x * 100) + "%"], fuzz: ["failures", "Fuzz findings per run", String]}[s.id];
    card.append(trendChart(s.runs.map(r => ({time: r.time, [key[0]]: r.metrics[key[0]]})), key[0], key[1], key[2]));
    const flagged = s.runs.filter(r => r.regression.length).reverse();
    if (flagged.length) card.append(el("h3", {}, "Regression flags"), table([{t: "Run"}, {t: "Commits"}, {t: "What got worse"}], flagged.map(r => el("tr", {}, el("td", {}, r.id, el("small", {class: "mut"}, " " + when(r.time))),
      el("td", {}, r.flaky ? "same commit " + shortSha(r.commit) : r.commits ? `${shortSha(r.commits.from)} → ${shortSha(r.commits.to)}` : "unknown"),
      el("td", {}, r.flaky ? el("div", {}, tag("WARN"), " flaky or environment: result changed on the same commit") : null, r.regression.map(w => el("div", {}, w)))))));
    card.append(el("h3", {}, "Recent runs"), table([{t: "Result"}, {t: "Run"}, {t: "Commit"}, {t: "Outcome"}], s.runs.slice(-8).reverse().map(r => el("tr", {}, el("td", {}, tag(r.ok ? "PASS" : "FAIL")), el("td", {}, el("button", {on: {click: () => { location.hash = "#/runs/" + encodeURIComponent(r.id); }}}, r.id)), el("td", {}, el("code", {}, shortSha(r.commit))), el("td", {}, r.text)))));
    v.append(card);
  }
  const b = d.bench, form = el("form", {}), msg = el("p", {class: "mut", role: "status"});
  const f = (name, label, ph) => [el("label", {for: "b-" + name}, label), el("input", {type: "text", id: "b-" + name, name, placeholder: ph || "", autocomplete: "off"})];
  const res = el("select", {id: "b-result", name: "result", "aria-label": "Result"}, ["pass", "partial", "fail"].map(x => el("option", {value: x}, x)));
  form.append(...f("phone_model", "Phone model", "Pixel 8, iPhone 15, ..."), el("label", {for: "b-result"}, "Result (pass = attached and passed data)"), res, ...f("band", "Band or ARFCN (optional)", "n78 / 632628"), ...f("commit", "gNB commit (optional, git sha)"),
    el("label", {for: "b-notes"}, "Notes"), el("textarea", {id: "b-notes", name: "notes", rows: 3, placeholder: "Signal, what the phone showed, what broke"}), el("p", {}, el("button", {type: "submit"}, "Save bench result")), msg);
  form.addEventListener("submit", async e => {
    e.preventDefault(); const body = Object.fromEntries(new FormData(form));
    try { const r = await fetch("/api/bench", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)}), j = await r.json(); if (!r.ok) throw new Error(j.error); msg.textContent = "Saved " + j.id; await renderRuns(); await tests(); }
    catch (err) { msg.textContent = "Not saved: " + err.message; }
  });
  v.append(el("div", {class: "card"}, el("h2", {}, "Manual bench tests"), b.phones.length ? table([{t: "Phone"}, {t: "Last result"}, {t: "Tries", n: 1}, {t: "When"}, {t: "Last passing commit"}, {t: "Flag"}], b.phones.map(p => el("tr", {}, el("td", {}, p.phone_model), el("td", {}, tag(p.last_result === "pass" ? "PASS" : p.last_result === "fail" ? "FAIL" : "WARN"), " ", p.last_result), el("td", {class: "n"}, p.tries), el("td", {}, agoShort(p.last_time)), el("td", {}, p.last_pass_commit ? el("code", {}, shortSha(p.last_pass_commit)) : "-"),
    el("td", {}, p.regression ? [tag("FAIL"), " worse than the previous try" + (p.regression_commits && (p.regression_commits.from || p.regression_commits.to) ? ` (${shortSha(p.regression_commits.from)} → ${shortSha(p.regression_commits.to)})` : "")] : "")))) : el("p", {class: "mut"}, "No bench tests recorded yet."),
    b.entries.length ? el("div", {}, el("h3", {}, "Log"), table([{t: "When"}, {t: "Phone"}, {t: "Result"}, {t: "Notes"}], b.entries.slice(0, 30).map(e => el("tr", {}, el("td", {}, when(e.time)), el("td", {}, e.phone_model), el("td", {}, tag(e.result === "pass" ? "PASS" : e.result === "fail" ? "FAIL" : "WARN"), " ", e.result), el("td", {}, el("pre", {}, e.notes))))) ) : null,
    el("h3", {}, "Record a test"), form));
}

function shell(page) { page.replaceChildren(el("div", {class: "wrap"}, el("section", {id: "view", "aria-live": "polite"}))); }
window.HistoryPages = {
  hardware(page) { shell(page); return hardware(); },
  tests(page) { shell(page); return tests(); },
};
})();
