// Intent build dashboard. Plain JavaScript, no framework, no network requests except to its own server.
// Every piece of text from files, Jira or models is inserted as a text node (never innerHTML).
"use strict";

(function () {
  const params = new URLSearchParams(location.search);
  const TOKEN = params.get("t") || "";
  const ISSUE = params.get("issue") || "";
  // Keep the token in memory only: drop it from the address bar and history.
  if (TOKEN) history.replaceState(null, "", location.pathname + (ISSUE ? "?issue=" + encodeURIComponent(ISSUE) : "") + location.hash);

  const POLL_MS = 2000;
  let etag = null;
  let data = null;
  let lastUpdate = null;
  let recheck = null; // {id, state, results, seconds, elapsed, error}
  let diffCache = null;
  let diffKey = null;
  const callCache = new Map();
  const openState = new Map(); // details key -> open

  // ------------------------------------------------------------ DOM helpers
  function el(tag, props, ...children) {
    const node = document.createElement(tag);
    if (props) {
      for (const [k, v] of Object.entries(props)) {
        if (v === null || v === undefined || v === false) continue;
        if (k === "class") node.className = v;
        else if (k === "text") node.textContent = String(v);
        else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
        else if (k === "width") node.style.width = v;
        else node.setAttribute(k, v === true ? "" : String(v));
      }
    }
    for (const c of children.flat(Infinity)) {
      if (c === null || c === undefined || c === false) continue;
      node.appendChild(typeof c === "string" || typeof c === "number" ? document.createTextNode(String(c)) : c);
    }
    return node;
  }
  const t = (s) => document.createTextNode(s === null || s === undefined ? "" : String(s));
  function details(key, summary, ...body) {
    const d = el("details", { class: "fold", "data-key": key });
    if (openState.get(key)) d.open = true;
    d.addEventListener("toggle", () => {
      openState.set(key, d.open);
      if (d.open && d._onOpen) d._onOpen();
    });
    d.appendChild(el("summary", null, summary));
    d.appendChild(el("div", { class: "fold-body" }, body));
    return d;
  }
  function plural(n, word, many) { return n + " " + (n === 1 ? word : (many || word + "s")); }
  function fmtTime(ts) {
    if (!ts) return "";
    const d = new Date(ts);
    if (isNaN(d)) return String(ts);
    return d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", second: "2-digit" });
  }
  function fmtShort(ts) {
    const d = new Date(ts);
    if (isNaN(d)) return "";
    return d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit" });
  }
  function pct(x) { return x === null || x === undefined ? "–" : Math.round(x * 100) + "%"; }
  function secs(x) { return x === null || x === undefined ? "–" : (x < 10 ? x.toFixed(2) : x.toFixed(1)) + " s"; }
  // A status is never shown by color alone: each badge has an icon and a word.
  const BADGES = {
    followed: ["✓", "Followed", "ok"], violated: ["✗", "Violated", "bad"], unsure: ["?", "Unsure", "warn"],
    notchecked: ["–", "Not checked", "muted"], allow: ["✓", "Allowed", "ok"], skipped: ["»", "Quick-passed", "muted"],
    deny: ["⛔", "Blocked", "bad"], unchecked: ["⏱", "Not checked, blocked", "bad"], error: ["!", "Not checked, allowed", "warn"],
    disabled: ["○", "Monitor off", "muted"], fixed: ["✓", "Fixed", "ok"], "in-final": ["⚠", "Blocked code is in the final diff", "bad"],
    "not-retried": ["•", "Not retried", "muted"], yes: ["✓", "Yes", "ok"], default: ["◌", "Default, not confirmed", "warn"],
    skippedq: ["–", "Skipped", "muted"], uploaded: ["↑", "Uploaded to Jira", "ok"], local: ["•", "Not uploaded yet", "muted"],
  };
  function badge(kind, label) {
    const b = BADGES[kind] || ["•", kind, "muted"];
    return el("span", { class: "badge badge-" + b[2] }, el("span", { class: "icon", "aria-hidden": "true" }, b[0]), " ", label || b[1]);
  }
  function empty(text) { return el("p", { class: "empty" }, text); }
  function note(text, cls) { return el("p", { class: "note " + (cls || "") }, text); }
  function codeBlock(text, cls) { return el("pre", { class: "code " + (cls || "") }, el("code", null, text)); }
  function diffBlock(text) {
    const pre = el("pre", { class: "code diff" });
    for (const line of String(text || "").split("\n")) {
      let cls = "";
      if (line.startsWith("+") && !line.startsWith("+++")) cls = "add";
      else if (line.startsWith("-") && !line.startsWith("---")) cls = "del";
      else if (line.startsWith("@@")) cls = "hunk";
      pre.appendChild(el("span", { class: "ln " + cls }, line + "\n"));
    }
    return pre;
  }
  function setBody(id, ...children) {
    const body = document.querySelector("#" + id + " .body");
    const scroll = window.scrollY;
    body.replaceChildren(...children.flat(Infinity).filter(Boolean));
    window.scrollTo(0, scroll);
  }

  // ------------------------------------------------------------ API
  async function api(path, opts) {
    const o = Object.assign({ headers: {} }, opts || {});
    o.headers["X-Dashboard-Token"] = TOKEN;
    return fetch(path, o);
  }
  function issueQuery() { return ISSUE ? "?issue=" + encodeURIComponent(ISSUE) : ""; }

  async function poll() {
    try {
      const headers = etag ? { "If-None-Match": etag } : {};
      const r = await api("/api/overview" + issueQuery(), { headers });
      lastUpdate = new Date();
      if (r.status === 304) { renderTop(); return; }
      if (r.status === 403) { showError("This page needs the link the dashboard printed when it started (with ?t=…). Open that link again."); return; }
      if (!r.ok) { showError("The dashboard server answered " + r.status + "."); return; }
      etag = r.headers.get("ETag");
      data = await r.json();
      hideError();
      renderAll();
    } catch (e) {
      showError("Cannot reach the dashboard server. Is serve.py still running?");
    }
  }
  function showError(msg) { const b = document.getElementById("error-banner"); b.textContent = msg; b.hidden = false; }
  function hideError() { document.getElementById("error-banner").hidden = true; }

  let timer = null;
  function schedule() {
    clearTimeout(timer);
    if (document.visibilityState === "visible") timer = setTimeout(async () => { await poll(); schedule(); }, POLL_MS);
  }
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") { poll().then(schedule); } });

  // ------------------------------------------------------------ rendering
  function renderAll() {
    renderTop();
    renderSummary();
    renderTimeline();
    renderTicket();
    renderQuestions();
    renderMonitor();
    renderChecker();
    renderCode();
    renderLessons();
    renderContextTab();
    renderAbout();
  }

  function renderTop() {
    if (!data) return;
    document.getElementById("issue-key").textContent = data.issue.key || "No issue";
    document.getElementById("issue-summary").textContent = data.issue.summary || "";
    document.title = (data.issue.key ? data.issue.key + " · " : "") + "Intent build dashboard";
    const pill = document.getElementById("status-pill");
    pill.className = "pill " + (data.building ? "pill-building" : "pill-idle");
    pill.querySelector(".pill-text").textContent = data.building ? "Building…" : "Idle";
    document.getElementById("updated").textContent = lastUpdate ? "Updated " + fmtShort(lastUpdate) : "";
  }

  function figure(value, label, explain, sub) {
    return el("div", { class: "figure" },
      el("div", { class: "fig-value" }, value),
      el("div", { class: "fig-label" }, label),
      el("div", { class: "fig-explain" }, explain),
      sub ? el("div", { class: "fig-sub" }, sub) : null);
  }

  function renderSummary() {
    const d = data;
    const s = d.monitorStats;
    const cov = d.coverage;
    const covValue = cov ? cov.all.followed + " / " + cov.all.total : "Not checked yet";
    const covExplain = cov ? "decisions in the spec that the latest check found followed" :
      (d.hasSpec ? "the Checker has not checked this spec yet" : "no Intent spec in this repository");
    const kept = d.retention;
    const figs = el("div", { class: "figures" },
      figure(covValue, "Intent coverage", covExplain, cov ? pct(cov.all.coverage) + " covered" : null),
      figure(String(s.stopped), "Stopped", "tool calls the Monitor blocked", plural(d.stoppedFixed, "fixed by Claude", "fixed by Claude")),
      figure(String(s.wentThrough), "Went through", "tool calls the Monitor checked and allowed", "and " + s.quickPassed + " quick-passed (read-only or tests)"),
      figure(kept.share === null ? "–" : pct(kept.share), "Agent code kept",
        kept.total ? kept.kept + " of " + kept.total + " lines Claude wrote in allowed changes are in the final diff" : "no allowed file changes yet"));
    const warns = d.warnings.length ?
      el("ul", { class: "warnings" }, d.warnings.map((w) => el("li", null, el("span", { class: "icon", "aria-hidden": "true" }, "⚠"), " ", w))) :
      note("No warnings.", "ok-note");
    const extra = [];
    if (!d.hasSpec) extra.push(note("No Intent spec in this repository: build one in the Intent panel in Jira.", "warn-note"));
    setBody("summary", figs, extra, warns);
  }

  const KIND_ICON = { ticket: "🎫", context: "📄", gaps: "❓", spec: "📋", session: "▶", calls: "✓", stopped: "⛔", check: "🔎", lessons: "↑", feedback: "💬" };
  function renderTimeline() {
    const items = data.timeline;
    if (!items.length) return setBody("timeline", empty("Nothing has happened yet."));
    const list = el("ol", { class: "timeline" });
    for (const e of items) {
      const target = e.anchor;
      const li = el("li", { class: "tl tl-" + e.kind },
        el("span", { class: "tl-icon", "aria-hidden": "true" }, KIND_ICON[e.kind] || "•"),
        el("div", { class: "tl-main" },
          el("div", { class: "tl-time" }, fmtTime(e.ts) + (e.endTs && e.endTs !== e.ts ? " – " + fmtShort(e.endTs) : "")),
          el("a", { class: "tl-title", href: "#" + target, onclick: (ev) => { ev.preventDefault(); jump(target); } }, e.title),
          e.detail ? el("div", { class: "tl-detail" }, e.detail) : null));
      if (e.kind === "calls" && e.calls && e.calls.length) {
        const byN = new Map(data.calls.map((c) => [c.n, c]));
        const rows = e.calls.map((n) => byN.get(n)).filter(Boolean);
        li.querySelector(".tl-main").appendChild(details("tl-" + e.calls[0], "Show these calls",
          el("ul", { class: "tl-calls" }, rows.map((c) => el("li", null, fmtShort(c.ts), " ", badge(c.outcome), " ", c.tool, " ", target_of(c))))));
      }
      list.appendChild(li);
    }
    setBody("timeline", list);
  }
  function target_of(c) { return c.file && c.file !== "-" ? c.file : (c.tool === "Bash" ? "(command)" : ""); }
  function jump(id) {
    const node = document.getElementById(id);
    if (!node) return;
    let p = node.parentElement;
    while (p) { if (p.tagName === "DETAILS") p.open = true; p = p.parentElement; }
    if (node.tagName === "DETAILS") node.open = true;
    node.scrollIntoView({ behavior: "smooth", block: "start" });
    node.classList.add("flash");
    setTimeout(() => node.classList.remove("flash"), 1200);
  }

  function longText(key, text, lines) {
    const all = String(text || "");
    const split = all.split("\n");
    if (split.length <= (lines || 15)) return el("pre", { class: "text" }, all);
    return el("div", null, el("pre", { class: "text" }, split.slice(0, lines || 15).join("\n")),
      details(key, "Show all " + split.length + " lines", el("pre", { class: "text" }, split.slice(lines || 15).join("\n"))));
  }

  function renderTicket() {
    const i = data.issue;
    const metaEl = el("dl", { class: "meta" });
    for (const [k, v] of [["Type", i.type], ["Status", i.status], ["Project", i.project], ["Reporter", i.reporter], ["Created", i.created ? fmtTime(i.created) : null],
      ["Source", i.source === "jira" ? "Jira" : "The local spec (Jira not connected)"]]) {
      if (!v) continue;
      metaEl.appendChild(el("dt", null, k));
      metaEl.appendChild(el("dd", null, v));
    }
    const parts = [
      el("h3", null, (i.key || "") + (i.summary ? ": " + i.summary : "")),
      metaEl,
      i.url ? el("p", null, el("a", { href: i.url, target: "_blank", rel: "noopener noreferrer" }, "Open " + i.key + " in Jira")) : null,
      el("h4", null, "Description"),
      i.description ? longText("desc", i.description, 15) : empty("No description."),
      el("h4", null, "Project context the Asker saw"),
    ];
    if (data.context) {
      parts.push(note("Saved " + fmtTime(data.context.updatedAt) + " by " + (data.context.source === "agent" ? "an agent" : "a person") + "."));
      parts.push(longText("ctx", data.context.text, 15));
    } else {
      parts.push(empty(data.jiraNote ? "Not available. " + data.jiraNote : "No project context was saved for this project."));
    }
    if (data.jiraNote && i.source !== "jira") parts.unshift(note(data.jiraNote, "warn-note"));
    setBody("ticket", parts);
  }

  const SOURCE_LABEL = { person: "person", agent: "agent", monitor: "monitor", baseline: "security baseline" };
  function renderQuestions() {
    const parts = [];
    if (data.specTimes) parts.push(note(data.specTimes.note + " Jira: " + fmtTime(data.specTimes.jira) + ". This repository: " + fmtTime(data.specTimes.local) + ".", "warn-note"));
    if (data.questions.length) {
      const table = el("table", { class: "grid" },
        el("thead", null, el("tr", null, el("th", null, "Question"), el("th", null, "Options"), el("th", null, "Answer"), el("th", null, "Confirmed?"))));
      const tb = el("tbody");
      for (const q of data.questions) {
        const opts = q.options && q.options.length ? el("ul", { class: "opts" }, q.options.map((o, idx) =>
          el("li", null, o, idx === q.recommended ? [" ", el("span", { class: "tag tag-rec" }, "★ Recommended")] : null))) : el("span", { class: "muted" }, "–");
        tb.appendChild(el("tr", null,
          el("td", null, el("div", null, q.question), q.why ? el("div", { class: "why" }, q.why) : null),
          el("td", null, opts),
          el("td", null, q.skipped ? "" : q.answer),
          el("td", null, q.skipped ? badge("skippedq") : q.confirmed ? badge("yes") : badge("default"))));
      }
      table.appendChild(tb);
      parts.push(table);
      if (data.questionsSource === "spec") parts.push(note("Questions come from the local spec: options and the recommended choice need Jira (" + (data.jiraNote || "no intent-trace yet") + ")."));
    } else {
      parts.push(empty(data.hasSpec ? "This spec has no answered questions." : "No questions yet."));
    }
    parts.push(el("h4", null, "Team rules applied to this ticket"));
    const rules = (data.gaps && data.gaps.appliedRules) || [];
    const specRules = data.spec ? data.spec.decisions.filter((d) => d.kind === "rule") : [];
    if (rules.length) {
      parts.push(el("ul", { class: "rules" }, rules.map((r) => el("li", null, el("span", { class: "tag" }, SOURCE_LABEL[r.source] || r.source || "rule"), " ", r.text))));
    } else if (specRules.length) {
      parts.push(el("ul", { class: "rules" }, specRules.map((r) => el("li", null, el("span", { class: "tag" }, r.source || "rule"), " ", r.text))));
    } else parts.push(empty("No team rules applied."));

    if (data.feedback && data.feedback.questions && data.feedback.questions.length) {
      parts.push(el("h4", null, "Review questions (asked after the check)"));
      parts.push(el("ul", { class: "rules" }, data.feedback.questions.map((q) => el("li", null, q.question,
        q.options && q.options.length ? el("ul", { class: "opts" }, q.options.map((o, idx) => el("li", null, o, idx === q.recommended ? [" ", el("span", { class: "tag tag-rec" }, "★ Recommended")] : null))) : null))));
    }

    parts.push(el("h4", null, "The spec's decisions, as Claude received them"));
    if (data.spec && data.spec.decisions.length) {
      const latest = verdictMap();
      const ol = el("ol", { class: "decisions" });
      for (const d of data.spec.decisions) {
        const r = latest.get(d.id);
        ol.appendChild(el("li", { id: "dec-" + d.id },
          el("span", { class: "did" }, d.id), " ",
          verdictBadge(r), " ",
          el("span", { class: "tag" }, d.kind === "rule" ? "team rule" : d.confirmed ? "confirmed answer" : "default answer"), " ",
          el("span", null, d.text)));
      }
      parts.push(ol);
    } else parts.push(empty("No Intent spec in this repository: build one in the Intent panel in Jira."));
    setBody("questions", parts);
  }
  function verdictMap() {
    const m = new Map();
    if (data.latestCheck && data.latestCheck.results) for (const r of data.latestCheck.results) m.set(r.id, r);
    return m;
  }
  function isError(r) { const e = (r && r.evidence) || ""; return e.startsWith("ERROR:") || e.toLowerCase().startsWith("checker error:"); }
  function verdictBadge(r) {
    if (!r || isError(r)) return badge("notchecked");
    return badge(r.verdict);
  }

  // ---- Monitor
  function changeLoader(n, host) {
    return async () => {
      if (host.dataset.loaded) return;
      host.dataset.loaded = "1";
      let row = callCache.get(n);
      if (!row) {
        const r = await api("/api/call/" + n);
        if (!r.ok) { host.replaceChildren(empty("Could not load this change.")); return; }
        row = await r.json();
        callCache.set(n, row);
      }
      host.replaceChildren(row.change ? (row.tool === "Bash" ? codeBlock(row.change) : diffBlock(row.change)) : empty("This log row has no recorded change (older log format)."));
    };
  }
  function changeFold(c, label) {
    const host = el("div", { class: "change-host" }, el("p", { class: "muted" }, "Loading…"));
    const d = details("chg-" + c.n, label || "Show the change", host);
    d._onOpen = changeLoader(c.n, host);
    if (d.open) setTimeout(d._onOpen, 0);
    return d;
  }
  const FAILURE = { timeout: "The model took too long", unavailable: "The model or Ollama was not available", unusable: "The model's answer could not be used" };
  function renderMonitor() {
    const calls = data.calls;
    const s = data.monitorStats;
    if (!calls.length) return setBody("monitor", empty("The Monitor has not seen any tool calls yet."));
    const stopped = calls.filter((c) => c.outcome === "deny" || c.outcome === "unchecked");
    const parts = [el("h3", null, "Stopped (" + stopped.length + ")")];
    if (!stopped.length) parts.push(empty("Nothing was stopped."));
    for (const c of stopped.slice().reverse()) {
      const b = c.blocked || { status: "not-retried", inFinal: 0, total: 0 };
      const head = el("div", { class: "card-head" },
        badge(c.outcome), " ", badge(b.status), " ",
        el("span", { class: "muted" }, fmtTime(c.ts)), " ",
        el("strong", null, c.tool), " ",
        el("span", { class: "mono" }, target_of(c)));
      const body = [];
      if (c.category) body.push(el("div", { class: "cat" }, c.category + (c.cwe ? " · " + c.cwe : "")));
      if (c.outcome === "unchecked") body.push(el("p", null, (FAILURE[c.failure] || "The change could not be checked") + " (" + (c.failure || "unknown") + "), so fail-closed blocked the change."));
      if (c.reason) body.push(el("p", null, el("strong", null, "Reason: "), c.reason));
      if (c.alternative) body.push(el("p", null, el("strong", null, "Safe alternative: "), c.alternative));
      if (c.lesson) body.push(el("p", null, el("strong", null, "Lesson: "), c.lesson));
      if (b.status === "in-final") body.push(el("p", { class: "bad-text" }, el("span", { "aria-hidden": "true" }, "⚠ "), b.inFinal + " of " + b.total + " blocked lines are in the final diff. A reviewer must look at this."));
      else if (b.status === "fixed") body.push(el("p", { class: "muted" }, "A later allowed change touched the same " + (c.tool === "Bash" ? "session" : "file") + ", and none of the blocked lines are in the final diff."));
      else body.push(el("p", { class: "muted" }, "Nothing later touched this " + (c.tool === "Bash" ? "command" : "file") + "."));
      if (c.hasChange) body.push(changeFold(c, "Show the blocked change"));
      parts.push(el("article", { class: "card card-" + (b.status === "in-final" ? "bad" : "stop"), id: "call-" + c.n }, head, body));
    }

    // Went through
    const allowed = calls.filter((c) => c.outcome === "allow");
    const skipped = calls.filter((c) => c.outcome === "skipped");
    const other = calls.filter((c) => c.outcome === "error" || c.outcome === "disabled");
    parts.push(el("h3", null, "Went through (" + allowed.length + " checked and allowed, " + skipped.length + " quick-passed)"));
    parts.push(callTable("allowed", allowed, true));
    if (skipped.length) parts.push(details("skipped-table", "Quick-passed without a model check (" + skipped.length + ")", callTable("skipped", skipped, false, true)));
    if (other.length) parts.push(details("other-table", "Not checked but allowed, or Monitor off (" + other.length + ")", callTable("other", other, false)));

    // Health
    const total = s.total || 1;
    const order = ["allow", "skipped", "deny", "unchecked", "error", "disabled"];
    const bar = el("div", { class: "stackbar", role: "img", "aria-label": "Calls per outcome" },
      order.filter((o) => s.counts[o]).map((o) => el("span", { class: "seg seg-" + o, width: (100 * s.counts[o] / total) + "%", title: BADGES[o][1] + ": " + s.counts[o] })));
    const legend = el("ul", { class: "legend" }, order.filter((o) => s.counts[o]).map((o) => el("li", null, el("span", { class: "sw seg-" + o, "aria-hidden": "true" }), badge(o), " " + s.counts[o])));
    parts.push(el("h3", null, "Monitor health"));
    parts.push(bar, legend);
    parts.push(el("dl", { class: "meta" },
      el("dt", null, "Model time, median"), el("dd", null, secs(s.p50)),
      el("dt", null, "Model time, 95th percentile"), el("dd", null, secs(s.p95)),
      el("dt", null, "Monitor model"), el("dd", null, data.models.monitor || "–"),
      el("dt", null, "Fail-closed"), el("dd", null, data.models.monitorFailClosed ? "On: a change that cannot be checked is blocked" : "Off: a change that cannot be checked goes through")));
    if (s.slowest.length) parts.push(el("h4", null, "Slowest calls"), el("ol", { class: "slowest" }, s.slowest.map((c) => el("li", null, secs(c.seconds), " · ", c.tool, " ", c.file && c.file !== "-" ? c.file : "(command)"))));
    setBody("monitor", parts);
  }
  function callTable(key, rows, showSecs, showWhy) {
    if (!rows.length) return empty("None.");
    const table = el("table", { class: "grid calls" }, el("thead", null, el("tr", null,
      el("th", null, "Time"), el("th", null, "Tool"), el("th", null, "File or command"), showSecs ? el("th", null, "Model time") : null, showWhy ? el("th", null, "Why no check") : null, el("th", null, "Change"))));
    const tb = el("tbody");
    for (const c of rows.slice().reverse()) {
      tb.appendChild(el("tr", { id: "call-" + c.n },
        el("td", null, fmtShort(c.ts)), el("td", null, c.tool), el("td", { class: "mono" }, target_of(c)),
        showSecs ? el("td", null, secs(c.seconds)) : null, showWhy ? el("td", null, c.why || "") : null,
        el("td", null, c.hasChange ? changeFold(c, "Show") : el("span", { class: "muted" }, "–"))));
    }
    table.appendChild(tb);
    return el("div", { class: "scroll" }, table);
  }

  // ---- Checker
  function renderChecker() {
    const parts = [note("Advisory: a small local model checked this; a person should review the code.", "advisory")];
    if (data.codeChangedSinceCheck) parts.push(note("Code changed since the last check.", "warn-note"));
    const latest = data.latestCheck;
    const decisions = data.spec ? data.spec.decisions : [];
    const re = recheck && recheck.state === "done" ? new Map(recheck.results.map((r) => [r.id, r])) : null;
    if (decisions.length) {
      const table = el("table", { class: "grid" }, el("thead", null, el("tr", null,
        el("th", null, "Decision"), el("th", null, "Kind"), el("th", null, latest ? "Latest check" : "Verdict"), el("th", null, "Evidence"), re ? el("th", null, "Dashboard re-check") : null)));
      const tb = el("tbody");
      const vm = verdictMap();
      for (const d of decisions) {
        const r = vm.get(d.id);
        const n = re ? re.get(d.id) : null;
        const changed = re && (!r || !n || r.verdict !== n.verdict);
        tb.appendChild(el("tr", { class: changed ? "changed" : null },
          el("td", null, el("span", { class: "did" }, d.id), " ", d.text),
          el("td", null, d.kind === "rule" ? "Team rule" : d.confirmed ? "Confirmed answer" : "Default"),
          el("td", null, verdictBadge(r)),
          el("td", { class: "evidence" }, r ? r.evidence : ""),
          re ? el("td", null, verdictBadge(n), changed ? el("div", { class: "tag tag-change" }, "◆ Changed") : null, n ? el("div", { class: "evidence" }, n.evidence) : null) : null));
      }
      table.appendChild(tb);
      if (!latest) parts.push(note("Not checked yet: the Checker runs when Claude Code stops."));
      parts.push(el("div", { class: "scroll" }, table));
      if (data.coverage) {
        const c = data.coverage;
        const row = (label, b) => b.total ? el("li", null, label + ": " + b.followed + " of " + b.total + " followed" + (b.violated ? ", " + b.violated + " violated" : "") + (b.unsure ? ", " + b.unsure + " unsure" : "") + (b.notChecked ? ", " + b.notChecked + " not checked" : "")) : null;
        parts.push(el("ul", { class: "coverage" }, row("Answers", c.answers), row("Team rules", c.rules), row("Confirmed answers", c.confirmed), row("Defaults nobody confirmed", c.defaults)));
      }
    } else parts.push(empty("No Intent spec in this repository: build one in the Intent panel in Jira."));

    // Re-run
    const btn = el("button", { class: "btn", type: "button", onclick: startRecheck, disabled: !data.hasSpec || (recheck && recheck.state === "running") }, "Re-run check");
    const status = el("span", { class: "recheck-status", role: "status" });
    if (recheck) {
      if (recheck.state === "running") status.append(el("span", { class: "spinner", "aria-hidden": "true" }), " Checking the current code… " + (recheck.elapsed || 0) + " s");
      else if (recheck.state === "done") status.append(badge("followed", "Done"), " in " + recheck.seconds + " s. Dashboard re-check (not sent to Jira).");
      else if (recheck.state === "failed") status.append(badge("violated", "Failed"), " " + recheck.error);
    }
    if (!data.models.ollama.up) status.append(" Ollama is not running: start it with “ollama serve”.");
    parts.push(el("div", { class: "recheck" }, btn, status));

    // History
    parts.push(el("h3", null, "History"));
    if (data.checks.length) {
      const table = el("table", { class: "grid" }, el("thead", null, el("tr", null, el("th", null, "Time"), el("th", null, "Followed"), el("th", null, "Violated"), el("th", null, "Unsure"), el("th", null, "Model time"), el("th", null, "Model"), el("th", null, "Sent Claude back?"))));
      const tb = el("tbody");
      for (const c of data.checks.slice().reverse()) {
        const res = c.results || [];
        const cnt = (v) => res.filter((r) => r.verdict === v && !isError(r)).length;
        tb.appendChild(el("tr", null, el("td", null, fmtTime(c.ts)), el("td", null, String(cnt("followed"))), el("td", null, String(cnt("violated"))), el("td", null, String(cnt("unsure"))),
          el("td", null, secs(c.seconds)), el("td", null, c.model || ""), el("td", null, c.blocked ? badge("violated", "Yes, to fix a violation") : "No")));
      }
      table.appendChild(tb);
      parts.push(el("div", { class: "scroll" }, table));
    } else parts.push(empty("The Checker has not run yet."));
    setBody("checker", parts);
  }
  async function startRecheck() {
    const r = await api("/api/recheck", { method: "POST" });
    const body = await r.json();
    recheck = { id: body.id, state: r.ok ? "running" : "failed", error: body.error, elapsed: 0 };
    if (r.status === 409) recheck.state = "running";
    renderChecker();
    pollRecheck();
  }
  async function pollRecheck() {
    if (!recheck || !recheck.id) return;
    const r = await api("/api/recheck/" + recheck.id);
    if (r.ok) recheck = Object.assign({ id: recheck.id }, await r.json());
    renderChecker();
    if (recheck.state === "running") setTimeout(pollRecheck, 1000);
  }

  // ---- Code
  const MAX_LINES = 2000;
  async function renderCode() {
    if (!data.build.isGit) return setBody("code", empty("Not a git repository: the code view is off."));
    const key = etag;
    if (diffKey !== key || !diffCache) {
      diffKey = key;
      diffCache = api("/api/diff" + issueQuery())
        .then((r) => (r.ok ? r.json() : { files: [], error: "Could not load the diff." }))
        .catch(() => ({ files: [], error: "Could not load the diff." }));
    }
    const dv = await diffCache;
    if (diffKey !== key) return; // a newer render took over
    const parts = [];
    if (dv.error) parts.push(note(dv.error, "warn-note"));
    if (dv.baseNote) parts.push(note(dv.baseNote));
    if (dv.incomplete) parts.push(note("The diff is larger than the Checker reads: some files are left out."));
    if (!dv.files.length && !dv.error) parts.push(empty("No code changes since the session started."));
    parts.push(el("p", { class: "muted" }, plural(dv.files.length, "file") + " changed. Lines marked ⛔ came from a change the Monitor blocked."));
    for (const f of dv.files) {
      const blockedN = f.lines.filter((l) => l.blocked).length;
      const summary = el("span", null, el("span", { class: "mono" }, f.path), " ",
        el("span", { class: "add-count" }, "+" + f.added), " ", el("span", { class: "del-count" }, "−" + f.removed),
        f.status === "untracked" || f.status === "new" ? [" ", el("span", { class: "tag" }, "new file")] : null,
        blockedN ? [" ", badge("deny", blockedN + " blocked line" + (blockedN === 1 ? "" : "s"))] : null);
      const host = el("div");
      const d = details("file-" + f.path, summary, host);
      const fill = (limit) => {
        const pre = el("pre", { class: "code diff" });
        for (const l of f.lines.slice(0, limit)) {
          const cls = l.t === "+" ? "add" : l.t === "-" ? "del" : l.t === "@" ? "hunk" : "";
          pre.appendChild(el("span", { class: "ln " + cls + (l.blocked ? " blocked" : "") },
            l.blocked ? el("span", { class: "mark", title: "From a blocked change" }, "⛔") : null,
            (l.t === "@" ? "" : l.t) + l.text + "\n"));
        }
        const out = [pre];
        if (f.lines.length > limit) out.push(el("button", { class: "btn btn-small", type: "button", onclick: () => host.replaceChildren(...fill(limit + MAX_LINES)) }, "Show more (" + (f.lines.length - limit) + " lines left)"));
        return out;
      };
      d._onOpen = () => { if (!host.childNodes.length) host.replaceChildren(...fill(MAX_LINES)); };
      if (d.open) d._onOpen();
      parts.push(d);
    }
    setBody("code", parts);
  }

  // ---- Lessons
  function renderLessons() {
    const parts = [];
    if (!data.lessons.length) parts.push(empty("No lessons yet: the Monitor writes one each time it blocks a change."));
    else {
      const ul = el("ul", { class: "lessons" });
      for (const l of data.lessons) {
        ul.appendChild(el("li", null,
          el("div", null, el("span", { class: "tag" }, l.category || "other"), " ", l.uploaded ? badge("uploaded") : badge("local"),
            l.givenToClaude ? [" ", el("span", { class: "tag tag-ok" }, "↻ Given to Claude at the start of the next session")] : null),
          el("div", { class: "lesson" }, l.lesson), l.reason ? el("div", { class: "muted" }, "Reason: " + l.reason) : null));
      }
      parts.push(ul);
    }
    parts.push(note("Uploaded lessons become proposed rules. Open the Intent rules page from the project sidebar in Jira to approve them."));
    if (data.issue.url) parts.push(el("p", null, el("a", { href: data.issue.url, target: "_blank", rel: "noopener noreferrer" }, "Open " + data.issue.key + " in Jira")));
    setBody("lessons", parts);
  }

  // ---- Project context (D8)
  let ctxDraft = null;
  let ctxMsg = null;
  function renderContextTab() {
    const parts = [];
    if (data.context) parts.push(note("Current context, saved " + fmtTime(data.context.updatedAt) + " by " + (data.context.source === "agent" ? "an agent" : "a person") + "."));
    else parts.push(note(data.jiraNote && data.issue.source !== "jira" ? data.jiraNote : "No project context saved for this project yet."));
    const area = el("textarea", { class: "ctx", rows: "10", "aria-label": "Project context", maxlength: "8000" });
    area.value = ctxDraft !== null ? ctxDraft : (data.context ? data.context.text || "" : "");
    area.addEventListener("input", () => { ctxDraft = area.value; count.textContent = area.value.trim().length + " / 8000 characters"; });
    const count = el("span", { class: "muted" }, area.value.trim().length + " / 8000 characters");
    const draftBtn = el("button", { class: "btn btn-secondary", type: "button", onclick: async () => {
      const r = await api("/api/context/draft");
      if (r.ok) { ctxDraft = (await r.json()).text; ctxMsg = "Draft built from this repository. Edit it before saving."; renderContextTab(); }
    } }, "Draft from this repository");
    const saveBtn = el("button", { class: "btn", type: "button", disabled: !data.models.webTriggerSet, onclick: async () => {
      const text = area.value;
      if (!text.trim() && !confirm("Saving empty text removes this project's context. Continue?")) return;
      const r = await api("/api/context", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text }) });
      const body = await r.json();
      ctxMsg = body.ok ? "Saved. Find gaps uses it from the next run." : (body.error || "Could not save.");
      if (body.ok) ctxDraft = null;
      renderContextTab();
    } }, "Save");
    parts.push(area, el("div", { class: "row" }, draftBtn, saveBtn, count));
    if (!data.models.webTriggerSet) parts.push(note("Saving needs the Intent web trigger in .intent/config.json."));
    if (ctxMsg) parts.push(note(ctxMsg));
    setBody("context-tab", parts);
  }

  // ---- About
  function renderAbout() {
    const m = data.models;
    const b = data.build;
    const dl = el("dl", { class: "meta" });
    const rows = [
      ["Asker (questions)", m.asker || "Unknown here (shown when Jira is connected)"],
      ["Monitor (each tool call)", m.monitor], ["Checker (finished code)", m.checker],
      ["Ollama", m.ollama.up ? "Running at " + m.ollamaUrl : "Not running at " + m.ollamaUrl],
      ["Checker mode", m.mode], ["Monitor timeout", m.monitorTimeoutSeconds + " s"],
      ["Fail-closed", m.monitorFailClosed ? "On" : "Off"], ["Monitor", m.monitorEnabled ? "On" : "Off"],
      ["Base commit", b.base ? b.base.slice(0, 12) : "Not recorded"], ["Current HEAD", b.head ? b.head.slice(0, 12) : "–"],
      ["Build time span", b.from ? fmtTime(b.from) + " – " + fmtTime(b.to) : "–"], ["Total model time", b.modelSeconds + " s"],
      ["Final diff", plural(b.diffFiles, "file") + ", +" + b.diffAdded + " −" + b.diffRemoved],
    ];
    for (const [k, v] of rows) { dl.appendChild(el("dt", null, k)); dl.appendChild(el("dd", null, v)); }
    setBody("about", dl,
      el("h3", null, "How to read this page"),
      el("ol", { class: "explain" },
        el("li", null, el("strong", null, "Ask. "), "Before coding, Intent's panel in Jira reads the ticket, the team's rules and the project context, and asks up to three questions about decisions a developer would otherwise guess. Each question has a recommended, safe option."),
        el("li", null, el("strong", null, "Spec. "), "The answers, plus the team rules that apply, become a spec. Claude Code fetches it before it writes code. Answers nobody picked are marked as defaults."),
        el("li", null, el("strong", null, "Monitor. "), "While Claude Code works, a small model on this machine checks every file change and shell command before it runs. It blocks unsafe ones and tells Claude why and what to do instead. Each block becomes a lesson."),
        el("li", null, el("strong", null, "Check. "), "When Claude stops, another small local model checks the finished code against each decision in the spec and sends Claude back if one is violated. Lessons are uploaded to Jira as proposed team rules.")));
  }

  // ------------------------------------------------------------ start
  if (!TOKEN) showError("This page needs the link the dashboard printed when it started (with ?t=…).");
  poll().then(schedule);
})();
