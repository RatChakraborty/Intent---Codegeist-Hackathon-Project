"use strict";
// Intent build dashboard. All text from files, Jira and models goes in with textContent (via h()).

const TOKEN = new URLSearchParams(location.search).get("t") || "";
history.replaceState(null, "", location.pathname + location.hash); // keep the token out of the address bar
const ISSUE = new URLSearchParams(location.search).get("issue") || "";
let etag = null, data = null, diffData = null, diffEtag = null, recheck = null;
const open = new Set(); // keys of expanded details, kept across re-renders

function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v == null || v === false) continue;
    if (k === "class") el.className = v;
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v === true ? "" : String(v));
  }
  for (const kid of kids.flat()) {
    if (kid == null || kid === false) continue;
    el.append(kid instanceof Node ? kid : document.createTextNode(String(kid)));
  }
  return el;
}
const $ = id => document.getElementById(id);
const fill = (id, ...kids) => { const el = $(id); el.replaceChildren(...kids.flat().filter(k => k != null && k !== false)); };
const pct = x => x == null ? "–" : Math.round(x * 100) + "%";
const time = ts => { if (!ts) return ""; const d = new Date(ts); return isNaN(d) ? String(ts) : d.toLocaleString(); };
const hhmm = ts => { if (!ts) return ""; const d = new Date(ts); return isNaN(d) ? String(ts) : d.toLocaleTimeString([], {hour: "2-digit", minute: "2-digit", second: "2-digit"}); };
const plural = (n, w, ws) => `${n} ${n === 1 ? w : (ws || w + "s")}`;

const OUTCOME = {
  allow: ["ok", "✓ Allowed"], deny: ["bad", "✕ Blocked"], unchecked: ["bad", "⏱ Not checked, blocked"],
  skipped: ["skip", "» Quick pass"], error: ["warn", "! Not checked, allowed"], disabled: ["skip", "○ Monitor off"],
};
const VERDICT = { followed: ["ok", "✓ Followed"], violated: ["bad", "✕ Violated"], unsure: ["warn", "? Unsure"] };
const BLOCKED = { fixed: ["ok", "✓ Fixed"], "in-final": ["bad", "⚠ Blocked code is in the final diff"], "not-retried": ["warn", "– Not retried"] };
const tag = (pair, extra) => h("span", { class: "tag " + pair[0] }, pair[1] + (extra ? " " + extra : ""));

async function api(path, opts = {}) {
  const headers = Object.assign({ "X-Dashboard-Token": TOKEN }, opts.headers || {});
  const r = await fetch(path, Object.assign({}, opts, { headers, cache: "no-store" }));
  return r;
}

function details(key, summary, ...body) {
  const d = h("details", {}, h("summary", {}, summary), ...body);
  if (open.has(key)) d.open = true;
  d.addEventListener("toggle", () => { d.open ? open.add(key) : open.delete(key); });
  return d;
}

// ---------- summary ----------
function renderSummary(o) {
  const cov = o.coverage, s = o.monitorStats, ret = o.retention, b = o.blockedSummary;
  const covBig = cov && cov.checked && cov.all ? `${cov.all.followed} / ${cov.all.total}` : "Not checked yet";
  const covSub = cov && cov.checked && cov.all
    ? `decisions followed in the latest check (${pct(cov.all.coverage)})`
    : (o.spec ? "no Checker run matches the current spec" : "no spec in this repository");
  const fig = (label, big, sub) => h("div", { class: "figure" }, h("div", { class: "label" }, label), h("div", { class: "big" }, big), h("div", { class: "sub" }, sub));
  fill("figures",
    fig("Intent coverage", covBig, covSub),
    fig("Stopped", String(s.stopped), `blocked calls; ${b.fixed} fixed by Claude`),
    fig("Went through", String(s.wentThrough), `checked and allowed, and ${s.quickPassed} quick-passed (read-only or tests)`),
    fig("Agent code kept", ret && ret.share != null ? pct(ret.share) : "–",
      ret && ret.total ? `${ret.kept} of ${ret.total} lines Claude wrote are in the final diff` : "no allowed file changes yet"));
  fill("warnings", (o.warnings || []).map(w => h("li", {}, w)));
}

// ---------- timeline ----------
function renderTimeline(o) {
  const ev = [];
  const add = (ts, cls, text, target, extra) => ev.push({ ts: ts || "", cls, text, target, extra });
  if (o.issue.created) add(o.issue.created, "info", `Ticket ${o.issue.key} created`, "ticket");
  if (o.context && o.context.updatedAt) add(o.context.updatedAt, "info", `Project context saved (${o.context.source === "agent" ? "by an agent" : "by a person"}): ${(o.context.text || "").split("\n")[0].slice(0, 120)}`, "ticket");
  if (o.gaps && o.gaps.at) add(o.gaps.at, "info", `Find gaps: ${plural((o.gaps.questions || []).length, "question")}, ${plural((o.gaps.appliedRules || []).length, "team rule")} applied`, "questions");
  if (o.spec) {
    const ds = o.spec.decisions, defaults = ds.filter(d => d.kind === "answer" && !d.confirmed).length;
    add(o.spec.createdAt, "info", `Spec built: ${plural(ds.length, "decision")}, of which ${defaults} ${defaults === 1 ? "is a default" : "are defaults"} nobody confirmed`, "questions");
  }
  for (const s of o.sessions || []) add(s.ts, "info", `Claude Code session started${s.lessonsInjected ? `: ${plural(s.lessonsInjected, "lesson")} from earlier blocks given to Claude` : ""}`, "about");
  // group runs of allow/skipped calls
  let run = [];
  const flush = () => {
    if (!run.length) return;
    const calls = run; run = [];
    add(calls[0].ts, "ok", `${plural(calls.length, "call")} went through`, "monitor",
      details("tl-" + calls[0].n, "show", h("ul", { class: "small" }, calls.map(c => h("li", {}, `${hhmm(c.ts)} ${c.tool} ${c.file || ""}: ${OUTCOME[c.outcome] ? OUTCOME[c.outcome][1] : c.outcome}${c.why ? " (" + c.why + ")" : ""}`)))));
  };
  for (const c of o.calls) {
    if (c.outcome === "allow" || c.outcome === "skipped") { run.push(c); continue; }
    flush();
    const what = c.outcome === "deny" ? `Blocked ${c.tool} ${c.file || ""}: ${c.category || "unsafe change"}${c.cwe ? " · " + c.cwe : ""}`
      : c.outcome === "unchecked" ? `Not checked (${c.failure || "failure"}), so blocked: ${c.tool} ${c.file || ""}`
      : `${OUTCOME[c.outcome] ? OUTCOME[c.outcome][1] : c.outcome}: ${c.tool} ${c.file || ""}`;
    add(c.ts, c.outcome === "deny" || c.outcome === "unchecked" ? "bad" : "warn", what, "call-" + c.n);
  }
  flush();
  for (const k of o.checks || []) {
    const n = { followed: 0, violated: 0, unsure: 0 };
    for (const r of k.results || []) if (n[r.verdict] != null) n[r.verdict]++;
    add(k.ts, n.violated ? "bad" : "ok", `Checker: ${n.followed} followed, ${n.violated} violated, ${n.unsure} unsure${k.blocked ? ": sent Claude back to fix a violation" : ""}`, "checker");
  }
  const up = (o.lessons || []).filter(l => l.uploaded);
  if (up.length) add(up[up.length - 1].ts, "info", `${plural(up.length, "lesson")} uploaded to Jira as proposed rules`, "lessons");
  if (o.feedback && o.feedback.at) add(o.feedback.at, "info", `Review asked ${plural((o.feedback.questions || []).length, "question")}`, "lessons");
  ev.sort((a, b) => String(a.ts).localeCompare(String(b.ts)));
  fill("timeline-list", ev.length ? ev.map(e => {
    const li = h("li", { class: e.cls }, h("span", { class: "when" }, time(e.ts)), e.text, " ", e.extra || null);
    li.addEventListener("click", ev2 => { if (ev2.target.closest("details")) return; const t = $(e.target); if (t) t.scrollIntoView(); });
    return li;
  }) : [h("li", {}, "Nothing has happened yet for this issue.")]);
}

// ---------- ticket ----------
function longText(key, text) {
  const lines = (text || "").split("\n");
  if (lines.length <= 15) return h("pre", { class: "wrap" }, text || "");
  return details(key, `Show all ${lines.length} lines`, h("pre", { class: "wrap" }, text));
}
function renderTicket(o) {
  const t = o.issue;
  const meta = [t.type, t.status, t.reporter ? "reported by " + t.reporter : null, t.created ? "created " + time(t.created) : null].filter(Boolean).join(" · ");
  const kids = [h("h3", {}, `${t.key || "No issue"}: ${t.summary || "(no title)"}`),
    meta ? h("div", { class: "muted small" }, meta) : null,
    h("div", { class: "muted small" }, t.source === "jira" ? "From Jira." : "From .intent/spec.json (local)."),
    longText("ticket-desc", t.description || "(no description)"),
    h("h3", {}, "Project context the Asker saw")];
  if (o.context) {
    kids.push(h("div", { class: "muted small" }, `Saved ${time(o.context.updatedAt)} ${o.context.source === "agent" ? "by an agent" : "by a person"}`), longText("ctx", o.context.text || ""));
  } else kids.push(h("p", { class: "muted" }, o.jiraEnabled ? "No project context saved for this project yet." : (o.jiraNote || "Not available.")));
  if (o.jiraNote && o.jiraEnabled) kids.push(h("div", { class: "note" }, o.jiraNote));
  fill("ticket-body", kids);
}

// ---------- questions ----------
function latestVerdicts(o) {
  const m = {};
  for (const r of (o.latestCheck && o.latestCheck.results) || []) m[r.id] = r;
  return m;
}
function renderQuestions(o) {
  const kids = [];
  if (o.gaps && (o.gaps.questions || []).length) {
    const answers = o.answers || [];
    kids.push(h("table", {}, h("thead", {}, h("tr", {}, ["Question", "Options", "Answer", "Confirmed?"].map(x => h("th", {}, x)))),
      h("tbody", {}, o.gaps.questions.map(q => {
        const a = answers.find(x => x.question === q.question);
        return h("tr", {},
          h("td", {}, q.question, q.why ? h("div", { class: "muted small" }, q.why) : null),
          h("td", {}, h("ul", {}, (q.options || []).map((opt, i) => h("li", {}, opt, i === q.recommended ? [" ", tag(["info", "Recommended"])] : null)))),
          h("td", {}, a ? a.answer : h("span", { class: "muted" }, "Skipped")),
          h("td", {}, a ? (a.confirmed ? tag(["ok", "✓ Yes"]) : tag(["warn", "Default, not confirmed"])) : tag(["skip", "Skipped"])));
      }))));
    const rules = o.gaps.appliedRules || [];
    if (rules.length) kids.push(h("h3", {}, "Team rules applied to this ticket"), h("ul", {}, rules.map(r =>
      h("li", {}, tag(["skip", r.source === "baseline" ? "security baseline" : r.source || "rule"]), " ", r.text))));
  } else {
    kids.push(h("p", { class: "muted" }, o.jiraEnabled ? "No Find gaps record in Jira for this issue yet." :
      "The questions and their options come from Jira. " + (o.jiraNote || "")));
  }
  if (o.specDrift) kids.push(h("div", { class: "note" }, `The spec in Jira is ${o.specDrift.newer === "jira" ? "newer" : "older"} than the one in this repository (Jira ${time(o.specDrift.jira)}, here ${time(o.specDrift.local)}).`));
  kids.push(h("h3", {}, "The spec's decisions, exactly as Claude received them"));
  if (o.spec) {
    const v = latestVerdicts(o);
    kids.push(h("table", {}, h("thead", {}, h("tr", {}, ["Id", "Decision", "Kind", "Latest verdict"].map(x => h("th", {}, x)))),
      h("tbody", {}, o.spec.decisions.map(d => h("tr", {},
        h("td", { class: "mono" }, d.id),
        h("td", {}, d.kind === "answer" ? [h("div", {}, d.question), h("div", {}, h("b", {}, "→ " + d.answer))] : d.text),
        h("td", {}, d.kind === "rule" ? tag(["skip", "team rule"]) : d.confirmed ? tag(["ok", "confirmed answer"]) : tag(["warn", "default"])),
        h("td", {}, v[d.id] ? tag(VERDICT[v[d.id].verdict] || ["skip", v[d.id].verdict]) : tag(["skip", "not checked"])))))));
    kids.push(h("div", { class: "muted small" }, `Spec built ${time(o.spec.createdAt)}.`));
  } else kids.push(h("p", { class: "muted" }, "No Intent spec in this repository: build one in the Intent panel in Jira."));
  fill("questions-body", kids);
}

// ---------- monitor ----------
async function loadChange(n, box) {
  box.replaceChildren(h("span", { class: "muted" }, "Loading…"));
  const r = await api(`/api/call/${n}`);
  const row = r.ok ? await r.json() : null;
  box.replaceChildren(row && row.change ? h("pre", {}, row.change) : h("span", { class: "muted" }, "No change recorded for this call."));
}
function changeDetails(c) {
  if (!c.hasChange) return null;
  const box = h("div");
  const d = details("chg-" + c.n, c.tool === "Bash" ? "Show the command" : "Show the change", box);
  const load = () => { if (d.open && !box.childNodes.length) loadChange(c.n, box); };
  d.addEventListener("toggle", load); load();
  return d;
}
function renderMonitor(o) {
  const calls = o.calls, s = o.monitorStats;
  const stopped = calls.filter(c => c.outcome === "deny" || c.outcome === "unchecked");
  const kids = [h("h3", {}, `Stopped (${stopped.length})`)];
  if (!stopped.length) kids.push(h("p", { class: "muted" }, calls.length ? "The Monitor did not stop anything." : "The Monitor has not seen any tool calls yet."));
  for (const c of stopped) {
    const st = c.blockedStatus;
    const cls = st ? (st.status === "fixed" ? "fixed" : st.status === "not-retried" ? "notretried" : "") : "";
    const dl = h("dl", {});
    const row = (k, v) => { if (v) dl.append(h("dt", {}, k), h("dd", {}, v)); };
    if (c.outcome === "unchecked") row("Why", `The check could not finish (${c.failure || "failure"}${c.error ? ": " + c.error : ""}), so fail-closed blocked the change.`);
    row("Reason", c.reason); row("Safe alternative", c.alternative); row("Lesson", c.lesson);
    if (st && st.blockedLinesTotal && c.tool !== "Bash") row("Blocked lines", `${st.blockedLinesInFinal} of ${st.blockedLinesTotal} are in the final diff`);
    kids.push(h("div", { class: "card " + cls, id: "call-" + c.n },
      h("div", { class: "head" }, h("span", { class: "when mono small" }, time(c.ts)), tag(OUTCOME[c.outcome]),
        h("b", {}, c.tool), h("span", { class: "mono" }, c.file || "(shell command)"),
        c.category ? tag(["bad", c.category + (c.cwe ? " · " + c.cwe : "")]) : null,
        st ? tag(BLOCKED[st.status]) : null),
      dl, changeDetails(c)));
  }
  const allowed = calls.filter(c => c.outcome === "allow" || c.outcome === "error" || c.outcome === "disabled");
  kids.push(h("h3", {}, `Went through (${allowed.length})`));
  if (allowed.length) kids.push(h("table", {}, h("thead", {}, h("tr", {}, ["Time", "Outcome", "Tool", "File or command", "Model seconds", ""].map(x => h("th", {}, x)))),
    h("tbody", {}, allowed.map(c => h("tr", { id: "call-" + c.n }, h("td", { class: "mono small" }, hhmm(c.ts)), h("td", {}, tag(OUTCOME[c.outcome] || ["skip", c.outcome])),
      h("td", {}, c.tool), h("td", { class: "mono small" }, c.file || "(shell command)"), h("td", {}, c.seconds != null ? c.seconds.toFixed(2) : "–"), h("td", {}, changeDetails(c)))))));
  const skipped = calls.filter(c => c.outcome === "skipped");
  if (skipped.length) kids.push(details("skipped", `Quick-passed without a model check (${skipped.length})`,
    h("table", {}, h("tbody", {}, skipped.map(c => h("tr", { id: "call-" + c.n }, h("td", { class: "mono small" }, hhmm(c.ts)), h("td", {}, c.tool),
      h("td", { class: "mono small" }, c.file || "(shell command)"), h("td", {}, tag(["skip", c.why || "skipped"])), h("td", {}, changeDetails(c))))))));
  // health
  kids.push(h("h3", {}, "Monitor health"));
  const colors = { allow: "#1f845a", deny: "#c9372c", unchecked: "#ae2e24", skipped: "#8590a2", error: "#a54800", disabled: "#c1c7d0" };
  const bar = h("div", { class: "bar", role: "img", "aria-label": "Calls per outcome" });
  for (const [k, n] of Object.entries(s.counts)) {
    if (!n) continue;
    const sp = h("span", { title: `${OUTCOME[k][1]}: ${n}` }, String(n));
    sp.style.width = (100 * n / Math.max(1, s.total)) + "%"; sp.style.background = colors[k];
    bar.append(sp);
  }
  kids.push(s.total ? bar : h("p", { class: "muted" }, "No calls yet."),
    h("div", { class: "legend" }, Object.entries(s.counts).map(([k, n]) => { const i = h("i"); i.style.background = colors[k]; return h("span", {}, i, `${OUTCOME[k][1]}: ${n}`); })),
    h("p", {}, `Model time per checked call: median ${s.p50 != null ? s.p50.toFixed(2) + " s" : "–"}, 95th percentile ${s.p95 != null ? s.p95.toFixed(2) + " s" : "–"}. Model: ${o.models.monitor || "default"}. Fail-closed: ${o.config.monitorFailClosed ? "on (a call that cannot be checked is blocked)" : "off"}, timeout ${o.config.monitorTimeoutSeconds} s.`));
  if (s.slowest.length) kids.push(details("slowest", "Slowest 5 calls", h("ul", {}, s.slowest.map(c => h("li", {}, `${c.seconds.toFixed(2)} s · ${c.tool} ${c.file || ""} · ${OUTCOME[c.outcome] ? OUTCOME[c.outcome][1] : c.outcome}`)))));
  fill("monitor-body", kids);
}

// ---------- checker ----------
function renderChecker(o) {
  const kids = [h("div", { class: "note" }, "Advisory: a small local model checked this; a person should review the code.")];
  if (o.codeChangedSinceCheck) kids.push(h("div", { class: "warnings" }, h("li", {}, "Code changed since the last check.")));
  const latest = o.latestCheck;
  const re = recheck && recheck.state === "done" ? Object.fromEntries((recheck.results || []).map(r => [r.id, r])) : null;
  const kind = d => d.kind === "rule" ? "team rule" : d.confirmed ? "confirmed answer" : "default";
  if (o.spec) {
    const v = latestVerdicts(o);
    const head = ["Decision", "Kind", "Verdict", "Evidence"].concat(re ? ["Dashboard re-check (not sent to Jira)"] : []);
    kids.push(h("h3", {}, latest ? `Latest check, ${time(latest.ts)} (${latest.model}, ${latest.seconds != null ? latest.seconds + " s" : ""})` : "Latest check"),
      latest ? null : h("p", { class: "muted" }, "Not checked yet for the current spec."),
      h("table", {}, h("thead", {}, h("tr", {}, head.map(x => h("th", {}, x)))), h("tbody", {}, o.spec.decisions.map(d => {
        const r = v[d.id], n = re && re[d.id];
        const changed = n && r && n.verdict !== r.verdict;
        return h("tr", { class: changed ? "changed" : null },
          h("td", {}, h("span", { class: "mono" }, d.id + " "), d.kind === "answer" ? d.answer : d.text),
          h("td", {}, kind(d)),
          h("td", {}, r ? tag(VERDICT[r.verdict] || ["skip", r.verdict]) : tag(["skip", "not checked"])),
          h("td", { class: "mono small" }, r ? r.evidence : ""),
          re ? h("td", {}, n ? [tag(VERDICT[n.verdict] || ["skip", n.verdict]), changed ? " changed" : "", h("div", { class: "mono small" }, n.evidence)] : "–") : null);
      }))));
  } else kids.push(h("p", { class: "muted" }, "No Intent spec in this repository: build one in the Intent panel in Jira."));
  const btn = h("button", { onclick: startRecheck, disabled: (recheck && recheck.state === "running") || !o.spec }, "Re-run check");
  let status = null;
  if (recheck) {
    status = recheck.state === "running" ? `Checking the current working tree… ${recheck.seconds || 0} s`
      : recheck.state === "done" ? `Re-check done in ${recheck.seconds} s with ${recheck.model}. Shown beside the stored verdicts; nothing was written or sent.`
      : `Re-check failed: ${recheck.error}`;
  }
  kids.push(h("div", { class: "row" }, btn, status ? h("span", { class: recheck.state === "failed" ? "tag bad" : "muted" }, status) : null,
    o.models.ollamaUp ? null : h("span", { class: "tag warn" }, "! Ollama is not running: start the Ollama app or run `ollama serve`")));
  kids.push(h("h3", {}, `History (${(o.checks || []).length})`));
  if ((o.checks || []).length) kids.push(h("table", {}, h("thead", {}, h("tr", {}, ["Time", "Followed", "Violated", "Unsure", "Seconds", "Model", "Sent Claude back"].map(x => h("th", {}, x)))),
    h("tbody", {}, o.checks.slice().reverse().map(k => {
      const n = { followed: 0, violated: 0, unsure: 0 };
      for (const r of k.results || []) if (n[r.verdict] != null) n[r.verdict]++;
      return h("tr", {}, h("td", { class: "mono small" }, time(k.ts)), h("td", {}, n.followed), h("td", {}, n.violated), h("td", {}, n.unsure),
        h("td", {}, k.seconds != null ? k.seconds : "–"), h("td", {}, k.model || ""), h("td", {}, k.blocked ? tag(["warn", "Yes"]) : "No"));
    }))));
  else kids.push(h("p", { class: "muted" }, "The Checker has not run yet. It runs when Claude Code stops."));
  fill("checker-body", kids);
}
async function startRecheck() {
  const r = await api("/api/recheck", { method: "POST" });
  const j = await r.json().catch(() => ({}));
  if (!r.ok && r.status !== 409) { recheck = { state: "failed", error: j.error || "could not start" }; renderChecker(data); return; }
  recheck = { id: j.id, state: "running", seconds: 0 };
  renderChecker(data);
  const poll = async () => {
    const p = await api(`/api/recheck/${recheck.id}`);
    if (p.ok) recheck = Object.assign({ id: recheck.id }, await p.json());
    renderChecker(data);
    if (recheck.state === "running") setTimeout(poll, 1000);
  };
  setTimeout(poll, 1000);
}

// ---------- code ----------
function renderCode() {
  const d = diffData;
  if (!d) { fill("code-body", h("p", { class: "muted" }, "Loading…")); return; }
  if (!d.available) { fill("code-body", h("p", { class: "muted" }, d.reason)); return; }
  const kids = [h("p", { class: "muted small" }, `Diff against ${d.base ? d.base.slice(0, 10) : "HEAD"}, plus new files. Lines marked in red came from a change the Monitor blocked.`)];
  if (d.note) kids.push(h("div", { class: "note" }, d.note));
  if (d.incomplete) kids.push(h("div", { class: "note" }, "The diff was too large and was cut short, as the Checker sees it."));
  if (!d.files.length) kids.push(h("p", { class: "muted" }, "No code changes yet."));
  for (const f of d.files) {
    const pre = h("pre", {});
    const show = lines => pre.replaceChildren(...lines.map(l => h("span", { class: "diffline " + l.k + (l.blocked ? " blocked" : "") }, l.t)));
    show(f.lines);
    const more = f.more ? h("button", { class: "secondary", onclick: () => { show(f.allLines); more.remove(); } }, `Show ${f.more} more lines`) : null;
    kids.push(details("file-" + f.file, h("span", {}, h("span", { class: "mono" }, f.file), " ", tag(["ok", "+" + f.added]), " ", tag(["bad", "−" + f.removed]), f.untracked ? [" ", tag(["info", "new file"])] : null), pre, more));
  }
  fill("code-body", kids);
}

// ---------- lessons ----------
function renderLessons(o) {
  const kids = [];
  const laterInjected = l => (o.sessions || []).some(s => s.ts > l.ts && s.lessonsInjected > 0);
  if ((o.lessons || []).length) kids.push(h("table", {}, h("thead", {}, h("tr", {}, ["Time", "Category", "Lesson", "Jira", "Next session"].map(x => h("th", {}, x)))),
    h("tbody", {}, o.lessons.map(l => h("tr", {}, h("td", { class: "mono small" }, time(l.ts)), h("td", {}, tag(["bad", l.category || "lesson"])),
      h("td", {}, l.lesson || "", l.reason ? h("div", { class: "muted small" }, l.reason) : null),
      h("td", {}, l.uploaded ? tag(["ok", "✓ Uploaded as a proposed rule"]) : tag(["skip", "Not uploaded yet"])),
      h("td", {}, laterInjected(l) ? "Given to Claude at the start of the next session" : "–"))))));
  else kids.push(h("p", { class: "muted" }, "No lessons yet. A lesson is written each time the Monitor blocks a change."));
  if (o.feedback && (o.feedback.questions || []).length) kids.push(h("h3", {}, "Review questions"), h("ul", {}, o.feedback.questions.map(q => h("li", {}, q.question))));
  kids.push(h("p", { class: "muted small" }, `Approved rules live in Jira. Open issue ${o.issue.key || ""} and use "Open the Intent rules page from the project sidebar".`));
  fill("lessons-body", kids);
}

// ---------- project context tab ----------
let ctxDraft = null, ctxMsg = null;
function renderContextTab(o) {
  const kids = [];
  if (o.context) kids.push(h("div", { class: "muted small" }, `Current context, saved ${time(o.context.updatedAt)} ${o.context.source === "agent" ? "by an agent" : "by a person"}:`), longText("ctx-tab", o.context.text || ""));
  else kids.push(h("p", { class: "muted" }, o.jiraEnabled ? "No project context saved for this project yet." : "The saved context is read from Jira. " + (o.jiraNote || "")));
  const ta = h("textarea", { "aria-label": "Project context", maxlength: "8000", placeholder: "Describe the code base: what it does, its layout, its API, how to run its tests." });
  if (ctxDraft != null) ta.value = ctxDraft;
  ta.addEventListener("input", () => { ctxDraft = ta.value; });
  const draft = h("button", { class: "secondary", onclick: async () => {
    const r = await api("/api/context/draft"); const j = await r.json(); ctxDraft = j.text || ""; ta.value = ctxDraft; } }, "Draft from this repository");
  const save = h("button", { onclick: async () => {
    const text = ta.value;
    if (!text.trim() && !confirm("Saving empty text removes the project context. Continue?")) return;
    const r = await api("/api/context", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }) });
    const j = await r.json().catch(() => ({}));
    ctxMsg = j.ok ? ["ok", "Saved. Find gaps uses it from the next run."] : ["bad", j.error || "Could not save."];
    renderContextTab(data);
  } }, "Save to Jira");
  kids.push(h("h3", {}, "Edit"), ta, h("div", { class: "row" }, draft, save, ctxMsg ? tag(ctxMsg) : null,
    h("span", { class: "muted small" }, "Nothing is sent until you click Save.")));
  // keep the textarea if the user is typing
  const host = $("context-body");
  if (host.contains(document.activeElement) && document.activeElement.tagName === "TEXTAREA") return;
  fill("context-body", kids);
}

// ---------- about ----------
function renderAbout(o) {
  const b = o.build, m = o.models, c = o.config;
  const rows = [["Asker (questions)", m.asker || "Forge LLM (from Jira)"], ["Monitor model", m.monitor || "default"], ["Checker model", m.checker],
    ["Ollama", `${m.ollama}: ${m.ollamaUp ? "running" : "not running"}`], ["Checker mode", c.mode],
    ["Monitor", `timeout ${c.monitorTimeoutSeconds} s, fail-closed ${c.monitorFailClosed ? "on" : "off"}`],
    ["Base commit", b.base ? b.base.slice(0, 12) : "none"], ["Current HEAD", b.head ? b.head.slice(0, 12) : "none"],
    ["Build span", b.firstAt ? `${time(b.firstAt)} to ${time(b.lastAt)}` : "no tool calls yet"], ["Monitor model time", `${b.modelSeconds} s in total`]];
  fill("about-body",
    h("table", {}, h("tbody", {}, rows.map(([k, v]) => h("tr", {}, h("th", {}, k), h("td", {}, v))))),
    h("h3", {}, "How to read this page"),
    h("ol", {},
      h("li", {}, h("b", {}, "Find gaps. "), "On the Jira issue, Intent asks up to three questions about decisions the ticket leaves open, each with a recommended safe option."),
      h("li", {}, h("b", {}, "Build a spec. "), "The answers and the team's approved rules become numbered decisions. Claude Code fetches them before it writes code."),
      h("li", {}, h("b", {}, "Monitor. "), "Before every file change and shell command, a small local model checks it. Unsafe changes are blocked with a reason and a safe alternative; if the check cannot finish, the change is blocked too (fail-closed)."),
      h("li", {}, h("b", {}, "Check and learn. "), "When Claude stops, a second local model checks each decision against the code. Every block becomes a lesson for the next session and a proposed team rule in Jira.")));
}

// ---------- loop ----------
function render() {
  const o = data;
  $("issue-key").textContent = o.issue.key || "";
  $("issue-summary").textContent = o.issue.summary || "";
  document.title = `${o.issue.key || "Intent"} · Intent build dashboard`;
  const pill = $("status-pill");
  pill.textContent = o.building ? "Building…" : "Idle";
  pill.className = "pill" + (o.building ? " building" : "");
  $("updated").textContent = "Updated " + new Date().toLocaleTimeString();
  for (const [fn, id] of [[renderSummary, "summary"], [renderTimeline, "timeline"], [renderTicket, "ticket"], [renderQuestions, "questions"],
    [renderMonitor, "monitor"], [renderChecker, "checker"], [renderLessons, "lessons"], [renderContextTab, "context-tab"], [renderAbout, "about"]]) {
    try { fn(o); } catch (e) { console.error(id, e); }
  }
}
async function poll() {
  try {
    const r = await api("/api/overview" + (ISSUE ? "?issue=" + encodeURIComponent(ISSUE) : ""), { headers: etag ? { "If-None-Match": etag } : {} });
    if (r.status === 403) { $("fatal").hidden = false; $("fatal").textContent = "This page needs the link the dashboard printed in the terminal (it carries an access token). Open that link again."; return; }
    if (r.status === 200) { etag = r.headers.get("ETag"); data = await r.json(); $("fatal").hidden = true; render(); }
    else if (r.status === 304 && data) $("updated").textContent = "Updated " + new Date().toLocaleTimeString();
    const d = await api("/api/diff", { headers: diffEtag ? { "If-None-Match": diffEtag } : {} });
    if (d.status === 200) { diffEtag = d.headers.get("ETag"); diffData = await d.json(); renderCode(); }
    else if (!diffData) renderCode();
  } catch (e) {
    $("fatal").hidden = false; $("fatal").textContent = "The dashboard server is not answering. Is serve.py still running?";
  }
}
async function loop() { if (!document.hidden) await poll(); setTimeout(loop, 2000); }
document.addEventListener("visibilitychange", () => { if (!document.hidden) poll(); });
loop();
