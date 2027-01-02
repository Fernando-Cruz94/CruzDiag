"use strict";
/* Window of the technician edition (design A3). The client edition does not include it. */

const MENU = [["home", "E80F"], ["scan", "E768"], ["device", "E977"], ["reports", "E8A5"], ["settings", "E713"]];
/* How each line of "This PC" is written, by the name of its fact. */
const PC = {
  "device.pc_name": (v) => ["home.name", {}, esc(v.name)],
  "device.user": (v) => ["device.user", {}, esc(v.name)],
  "device.system": (v) => ["home.system", {}, esc(v.name.replace(/^Microsoft /, ""))],
  "check.memory": (v) => ["home.memory", {}, t("home.gb", { n: v.size })],
  "check.windows_disk": (v) => ["home.disk", { drive: v.drive }, t("home.used", { n: 100 - v.n })],
  "device.restart": (v) => ["home.restarted", {}, v.days === 0 ? t("home.today") : v.days === 1 ? t("home.day") : t("home.days", { n: v.days })],
};
const PC_NAMES = { "device.pc_name": "home.name", "device.user": "device.user", "device.system": "home.system", "check.memory": "home.memory", "check.windows_disk": "check.windows_disk", "device.restart": "home.restarted" };

const symptomKey = (name) => ({ full: "home.full_name", manual: "scan.manual" }[name] || `symptom.${name}`);
const bar = (key, action = "") => `<div class="top">${title(key)}${action}</div>`;
const line = (name, value) => `<dt>${name}</dt><dd>${value}</dd>`;
/* The button itself says that it was copied, so the page does not move. */
const command = (text) => `<div class="box"><code>${esc(text)}</code><button class="btn" data-do="copyCommand" aria-live="polite">${icon("E8C8")}<span>${t("failure.copy")}</span></button></div>`;
const badge = (status, text) => `<span class="badge ${status}">${icon(ICON[status])}${text}</span>`;

const heads = (keys) => `<thead><tr>${keys.map((key) => `<th scope="col">${t(key)}</th>`).join("")}</tr></thead>`;

/* A long time in seconds says nothing. */
const plainDuration = (n) => (n < 120 ? plain("home.seconds", { n }) : plain("home.minutes", { n: Math.round(n / 60) }));
const duration = (n) => esc(plainDuration(n));
const symptomRow = ({ name, steps, seconds, level }) => {
  const text = `<b>${t(symptomKey(name))}</b><span class="muted">${t(`home.${name}`)}</span>`;
  return `<tr><td><button class="pick" data-do="pick" value="${name}">${text}</button></td><td class="num">${steps.length}</td><td class="num">${duration(seconds)}</td><td>${t(`home.${level}`)}</td></tr>`;
};

const lastReport = (last) => {
  if (!last) return `<p class="muted">${t("home.no_report")}</p>`;
  const found = Object.entries(last.counts).filter(([, n]) => n).map(([status, n]) => badge(status, `${n} ${t(`status.${status}`)}`)).join("");
  const none = last.complete ? badge("ok", t("done.none")) : "";
  const date = new Date(last.date).toLocaleDateString(boot.language, { dateStyle: "medium" });
  return `${found || none}${last.complete ? "" : `<p class="muted">${t("incomplete.title")}</p>`}<dl>${line(t("home.symptom"), t(symptomKey(last.symptom)))}${line(t("home.date"), esc(date))}</dl>${link("openLast", "home.open_report")}`;
};

const thisPc = () => {
  if (!S.pc) return `<p class="muted" role="status">${t("home.reading")}</p>`;
  const lines = S.pc.map((fact) => {
    if (fact.skipped || fact.data === "device.not_present") return line(t(PC_NAMES[fact.name]), `<span class="muted">${t(fact.data)}</span>`);
    const [key, values, html] = PC[fact.name](fact.values);
    return line(t(key, values), html);
  });
  return `<dl>${lines.join("")}</dl>`;
};

/* New scan. S.symptom is the symptom chosen, or "manual" after choosing checks by hand.
   S.picks has the names of the checks that will run. */
const module = (name) => S.home.modules.find((m) => m.name === name);
const symptomOf = (name) => S.home.symptoms.find((s) => s.name === name);
const choose = (name) => { S.symptom = name; S.picks = new Set(symptomOf(name)?.steps); };
/* Every check is always in the list, but some are only chosen in their level and mode. */
const ORDER = ["quick", "full", "deep"];
const usable = (m) => (m.level === "basic" || S.home.level === "advanced") && ORDER.indexOf(m.mode) <= ORDER.indexOf(S.home.mode);
const toggle = (name, on) => {
  const all = S.home.modules, at = all.indexOf(module(name));
  /* Each network layer needs the ones before it. tech.plan() makes sure of it too. */
  const linked = module(name).layer ? all.filter((m, n) => m.layer && (on ? n <= at : n >= at)) : [module(name)];
  linked.forEach((m) => S.picks[on ? "add" : "delete"](m.name));
  S.symptom = S.picks.size ? "manual" : "";
};
const estimate = () => {
  if (!S.picks.size) return t("scan.pick");
  const sum = () => Math.max(1, Math.round([...S.picks].reduce((total, name) => total + module(name).seconds, 0)));
  return t("scan.total", { n: S.picks.size, time: plainDuration(symptomOf(S.symptom)?.seconds ?? sum()) });
};

/* The search ignores accents and capital letters, and every word must appear. */
const simple = (text) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
const matches = (...keys) => {
  const text = simple(keys.map((key) => plain(key)).join(" "));
  return simple(S.query).split(/\s+/).every((word) => text.includes(word));
};

const symptomChoice = ({ name, seconds }) => {
  const text = `<span><b>${t(symptomKey(name))}</b><span class="muted">${t(`home.${name}`)}</span></span>`;
  return `<tr><td><label class="pick"><input type="radio" name="symptom" value="${name}"${S.symptom === name ? " checked" : ""}>${text}</label></td><td class="num">${duration(seconds)}</td></tr>`;
};
const moduleChoice = (m) => `<tr${usable(m) ? "" : ' class="off"'}><td><label class="pick"><input type="checkbox" name="module" value="${m.name}"${S.picks.has(m.name) ? " checked" : ""}${usable(m) ? "" : " disabled"}>${t(`check.${m.name}`)}</label></td><td>${t(`home.${m.level}`)}</td><td>${t(`mode.${m.mode}`)}</td><td>${t(`scan.${m.cost}`)}</td></tr>`;
const switcher = (name, key, options) => `<fieldset class="level"><legend>${t(key)}</legend>${options.map(([value, text]) =>
  `<label><input type="radio" name="${name}" value="${value}"${S.home[name] === value ? " checked" : ""}>${t(text)}</label>`).join("")}</fieldset>`;
const levels = () => switcher("mode", "mode.title", [["quick", "mode.quick"], ["full", "mode.full"], ["deep", "mode.deep"]])
  + switcher("level", "home.level", [["basic", "home.basic"], ["advanced", "home.advanced"]]);
/* The Deep mode takes long, and in the Basic level it only adds the test of the connection. */
const deepNote = () => (S.home.mode === "deep" ? `<section class="admin"><p>${t("scan.deep_note")}${S.home.level === "basic" ? ` ${t("scan.deep_basic")}` : ""}</p></section>` : "");
/* Without the permission the scan can still start, and it says what it had to skip. */
const needsAdmin = () => (S.home.level === "advanced" && !S.home.admin ? `<section class="admin"><p>${t("scan.needs_admin")}</p>${button("restartAsAdmin", "scan.restart_admin")}</section>` : "");

const choices = () => {
  const symptoms = S.home.symptoms.filter(({ name }) => matches(symptomKey(name), `home.${name}`, ...(name === "full" ? [] : [`symptom.${name}_text`])));
  const group = (layer, key, note = "") => {
    const rows = S.home.modules.filter((m) => m.layer === layer && matches(`check.${m.name}`, `doing.${m.name}`, key));
    return rows.length ? `<tr class="sub"><th colspan="4" scope="rowgroup"><b>${t(key)}</b>${note}</th></tr>${rows.map(moduleChoice).join("")}` : "";
  };
  const modules = group(false, "home.this_pc") + group(true, "scan.network", ` ${t("scan.order")}`);
  if (!symptoms.length && !modules) return `<div class="none" role="status"><p>${t("scan.none", { query: S.query.trim() })}</p>${link("clear", "scan.clear")}</div>`;
  return `<div>${symptoms.length ? `<table>${heads(["home.symptom", "home.time"])}<tbody>${symptoms.map(symptomChoice).join("")}</tbody></table>` : ""}</div>
    <div>${modules ? `<table class="tight">${heads(["scan.by_hand", "home.level", "mode.title", "scan.cost"])}<tbody>${modules}</tbody></table>` : ""}</div>`;
};
/* Only what depends on the choice, so the search keeps its cursor and the list its place. */
const refresh = () => {
  const active = mark(document.activeElement);
  document.getElementById("time").innerHTML = estimate();
  root.querySelector("[data-do=start]").disabled = !S.picks.size;
  document.getElementById("choices").innerHTML = choices();
  if (document.activeElement === document.body) focusOn(active);
};

/* Scanning and results: the same list, with what each check found so far. */
const running = () => S.screen === "scanning";
const part = () => (S.progress.part ? t("scan.percent", { n: S.progress.part }) : "");
const checkRow = (name, n) => {
  const check = S.progress.checks[n], now = running() && n === S.progress.checks.length;
  const state = check ? badge(check.status, t(`status.${check.status}`)) : now ? `<span class="badge testing">${t("scan.testing")}</span>`
    : running() ? `<span class="muted">${t("scan.waiting")}</span>` : badge("not_tested", t("status.not_tested"));
  const found = running() ? [] : S.found?.causes || []; // While scanning, S.found is of the scan before.
  const consequence = found.some((c) => c.consequences.includes(name));
  const main = found[0]?.check === name && check?.status !== "ok"; // An own site can fail with the web layer OK.
  const data = check ? t(`data.${check.data}`, check.values) + (consequence ? `, ${t("root.consequence")}` : "") : now ? `${t(`doing.${name}`)} <span id="part">${part()}</span>` : running() ? "" : t("scan.not_reached");
  return `<tr${now ? ' class="now" aria-current="step"' : main ? ' class="now"' : ""}><td><b>${n + 1}. ${t(`check.${name}`)}</b><span class="muted">${data}</span></td><td>${state}</td></tr>`;
};
const checkList = () => `<div><table>${heads(["report.check", "scan.state"])}<tbody>${S.progress.steps.map(checkRow).join("")}</tbody></table></div>`;
const scanLog = () => !S.progress.events.length ? "" : `<section><h2>${t("scan.log")}</h2><ol class="log">${S.progress.events.map((e) =>
  `<li><time>${esc(e.time)}</time><span>${t(`check.${e.name}`)}: ${t(`data.${e.data}`, e.values)}${e.corrected ? ` (${t("scan.corrected")})` : ""}</span></li>`).join("")}</ol></section>`;

/* How many checks ended in each status. The sum is always the total. */
const counts = () => {
  const { checks, total } = S.result, missing = total - checks.length;
  return ["critical", "warning", "ok", "skipped", "not_tested"].map((status) => {
    const n = checks.filter((check) => check.status === status).length + (status === "not_tested" ? missing : 0);
    return n ? badge(status, `${n} ${t(`status.${status}`)}`) : "";
  }).join("");
};
const summary = ({ complete, completed: done, total, to_review: n, skipped }) => [
  complete ? "" : `<b>${t("incomplete.title")}.</b> ${t("incomplete.count", { done, total })}`,
  n || (complete && !skipped && !S.found?.closed) ? t(n === 0 ? "done.none" : n === 1 ? "done.one" : "done.many", { n }) : "",
  S.found?.closed ? t("tech.sites_closed", { n: S.found.closed }) : "",
  skipped ? t("done.skipped", { n: skipped }) : "",
  complete || S.result.problems.length || S.result.received ? "" : t("scan.stopped"),
].filter(Boolean).join(" ");

/* The solution of a cause, if this scan has one. S.fixes says how it ended when it was used. */
const GOOD = ["solved", "undone", "practice"];
const outcome = (result) => badge(GOOD.includes(result) ? "ok" : ["kept", "running"].includes(result) ? "skipped" : "warning", t(`outcome.${result}`));
const solution = (key) => (S.fixes?.[key] === undefined ? "" : S.fixes[key] === "solved" ? `<div class="acts">${outcome("solved")}</div>`
  : `<div class="acts"><button class="btn main" data-do="solve" value="${key}">${t(key === "startup" ? "solve.startup_button" : key === "windows_disk" ? "solve.clean_button" : "solve.button")}</button>${S.fixes[key] ? outcome(S.fixes[key]) : ""}</div>`);

/* The causes. The first is open, and each of the others opens with a click. */
const seen = ({ check, data, values }) => `<li>${t(`check.${check}`)}: ${t(data, values)}</li>`;
const causeSteps = (cause) => `<p class="sure"><b>${t(`confidence.${cause.confidence}`)}</b></p><h3>${t("root.evidence")}</h3><ul class="seen">${cause.evidence.map(seen).join("")}</ul>
  ${cause.related ? `<p class="hint">${t("root.related", { title: plain(`${cause.related}.title`) })}</p>` : ""}${cause.unsure ? `<p class="hint">${t("root.unsure")}</p>` : ""}${solution(cause.key)}<h3>${t("root.why")}</h3><p>${t(`${cause.key}.why`)}</p>
  <h3>${t("root.fix")}</h3><ol class="steps">${plain(`${cause.key}.steps`).trim().split("\n").map((step) => `<li>${esc(step)}</li>`).join("")}</ol>
  <p>${t(`${cause.key}.command`)}</p>${command(cause.command)}`;
const details = (name, heading, body) => `<details data-name="${name}"${S.open.has(name) ? " open" : ""}><summary>${heading}</summary><div>${body}</div></details>`;
/* Not in the Quick mode: what all of it means, and advice that is not about a problem. */
const conclusion = () => (S.found.conclusion.length ? `<section class="verdict"><h2>${t("root.conclusion")}</h2>${S.found.conclusion.map((key) => `<p>${t(`verdict.${key}`)}</p>`).join("")}</section>` : "");
const care = () => (S.found.care.length ? `<section><h2>${t("root.care")}</h2><p class="muted">${t("root.care_note")}</p><ul class="seen">${S.found.care.map(([key, values]) => `<li>${t(`care.${key}`, values)}</li>`).join("")}</ul></section>` : "");
const causes = () => {
  const [first, ...others] = S.found.causes;
  const advice = S.found.clean ? `root.none_${S.result.symptom}` : S.result.to_review && !S.result.complete && !first ? "root.stopped_early" : "";
  return `${conclusion()}${S.found.unsettled ? `<p class="hint">${t("root.unsettled")}</p>` : ""}${advice ? `<p>${t(advice)}</p>` : ""}
    ${first ? `<section class="cause">${badge(first.status, t(first.layer ? "root.title" : "root.main"))}<h2>${t(`${first.key}.title`)}</h2>${causeSteps(first)}</section>` : ""}
    ${others.length ? `<section><h2>${t("root.others")}</h2>${others.map((c) => details(c.key, `${badge(c.status, t(`status.${c.status}`))}<b>${t(`${c.key}.title`)}</b>`, causeSteps(c))).join("")}</section>` : ""}
    ${S.found.mechanical ? `<p class="hint">${t("root.mechanical")}</p>` : ""}${care()}`;
};

/* The names of servers, sites, drivers and running or startup programs never reach the report. */
const pairs = (key, rows, note = "") => `<section><h2>${t(key)}</h2>${rows.length ? `<dl class="pairs">${rows.map(([name, html]) => line(esc(name), html)).join("")}</dl>` : `<p class="muted">${t("tech.top_none")}</p>`}${note}</section>`;
const answer = (good, key) => `<span class="st ${good ? "ok" : "warning"}">${icon(ICON[good ? "ok" : "warning"])}${t(key)}</span>`;
const amount = (key) => ([name, value]) => [name, t(key, { n: value.toLocaleString(boot.language, { minimumFractionDigits: 1, maximumFractionDigits: 1 }) })];
const extras = () => {
  const { servers, sites, programs, closings, services, devices, events, reports, updates, drivers, cards, bios, installed, recent, space, startup } = S.found;
  return [
    servers.length ? pairs("tech.dns_title", servers.map(([name, good]) => [name, answer(good, good ? "tech.dns_yes" : "tech.dns_no")])) : "",
    sites.length ? pairs("tech.sites", sites.map(([name, state]) => [name, answer(state === "open", `tech.site_${state}`)])) : "",
    space.length ? pairs("details.space", space.map((row) => [plain(row.label), t(row.data, row.values)]), `<p class="muted">${t("tech.space_note")}</p>`) : "",
    installed.length ? pairs("tech.installed", installed.map(([name, group]) => [name, t(`tech.group_${group}`)]), `<p class="muted">${t("tech.installed_note")}</p>`) : "",
    recent.length ? pairs("tech.recent", recent.map(([name, n]) => [name, t("tech.days_ago", { n })]), `<p class="muted">${t("tech.recent_note")}</p>`) : "",
    closings.length ? pairs("tech.closings", closings.map(([name, n]) => [name, esc(n)]), `<p class="muted">${t("tech.closings_note")}</p>`) : "",
    services.length ? pairs("tech.services", services.map(([name, state]) => [name, t(`tech.service_${state}`)])) : "",
    devices.length ? pairs("tech.devices", devices.map(([name, n, model]) => [name || plain("tech.device_unknown"), [t("tech.device_code", { n }), esc(model)].filter(Boolean).join(" · ")]), `<p class="muted">${t("tech.devices_note")}</p>`) : "",
    events.length ? pairs("tech.events", events.map(([name, n]) => [name, esc(n)]), `<p class="muted">${t("tech.events_note")}</p>`) : "",
    reports.length ? pairs("tech.reports", reports.map(([name, n]) => [name, esc(n)]), `<p class="muted">${t("tech.reports_note")}</p>`) : "",
    updates.length ? pairs("tech.updates", updates.map(([name, n]) => [name, esc(n)]), `<p class="muted">${t("tech.updates_note")}</p>`) : "",
    drivers.length ? pairs("tech.drivers", drivers.map(([name, state]) => [name || plain("tech.device_unknown"), t(`tech.driver_${state}`)]), `<p class="muted">${t("tech.drivers_note")}</p>`) : "",
    cards.length ? pairs("tech.cards", cards.map(([name, version]) => [name || plain("check.graphics"), esc(version)])) : "",
    bios.length ? pairs("tech.bios", bios.map(([maker, version]) => [maker || plain("check.bios"), esc(version)]), `<p class="muted">${t("tech.bios_note")}</p>`) : "",
    programs.memory || programs.processor ? `<div class="tops">${programs.memory ? pairs("tech.top_memory", programs.memory.map(amount("home.gb"))) : ""}${programs.processor ? pairs("tech.top_processor", programs.processor.map(amount("scan.percent"))) : ""}<p class="muted">${t("tech.top_note")}</p></div>` : "",
    startup?.length ? `<section>${details("startup", `<b>${t("root.startup", { n: startup.length })}</b>`, `<ul class="names">${startup.map((name) => `<li>${esc(name)}</li>`).join("")}</ul><p class="muted">${t("tech.startup_note")}</p>`)}${S.fixes?.startup === undefined ? "" : `<p class="hint">${t("solve.startup_note")}</p>${solution("startup")}`}</section>` : "",
  ].join("");
};

/* Solving. S.solve has the plan that Python prepared, and only that plan can be applied.
   phase: looking, choose, preview, ask, running or done. */
const STEPS = 7;
const state = ([key, values]) => t(key, values);
const notMade = () => `<span class="muted">${t("solve.not_made")}</span>`;
const changeRow = (c, made) => `<tr><td><b>${t(c.what)}</b>${c.name ? `<span class="muted">${esc(c.name)}</span>` : ""}</td>${
  c.before ? `<td>${state(c.before)}</td><td>${made ? state(c.after) : notMade()}</td>` : `<td colspan="2" class="muted">${t(made ? "solve.nothing_kept" : "solve.not_made")}</td>`}</tr>`;
/* Before it is made, the second column is how the PC is now. Afterwards, ``made`` has the
   positions of the ones that were made, or null if that is not known. */
const changeTable = (changes, ended = false, made = null) => `<table class="tight changes">${heads(["solve.what", ended ? "solve.before" : "solve.now", "solve.after"])}<tbody>${changes.map((c, n) => changeRow(c, !made || made.includes(n))).join("")}</tbody></table>`;
/* The step that is running, or how many are done. */
const stepNow = () => ({ looking: 2, choose: 2, preview: 2, ask: 3, running: Math.max(4, S.solve.step), done: S.solve.answer?.ok ? 8 : 2 }[S.solve.phase]);
const solveSteps = () => `<table>${heads(["solve.steps", "scan.state"])}<tbody>${Array.from({ length: STEPS }, (_, n) => n + 1).map((n) => {
  const now = n === stepNow(), stopped = S.solve.phase === "done" && S.solve.answer.stopped;
  if (stopped && n >= stopped && n < STEPS) return `<tr><td><b>${n}. ${t(`solve.step_${n}`)}</b></td><td>${n === stopped ? badge("warning", t("solve.stopped")) : notMade()}</td></tr>`;
  if (n === STEPS && S.solve.answer?.warning) return `<tr><td><b>${n}. ${t(`solve.step_${n}`)}</b></td><td>${badge("warning", t("solve.not_done"))}</td></tr>`;
  return `<tr${now ? ' class="now" aria-current="step"' : ""}><td><b>${n}. ${t(`solve.step_${n}`)}</b></td><td>${n < stepNow() ? badge("ok", t("solve.done_step"))
    : now ? `<span class="badge testing">${t("solve.now")}</span>` : `<span class="muted">${t("scan.waiting")}</span>`}</td></tr>`;
}).join("")}</tbody></table>`;
const leave = () => button(S.solve.from, `solve.to_${S.solve.from}`);
/* What can be cleaned, in two groups. An open browser is only closed if it is chosen. */
const placeRow = ({ id, size, admin, open }) => `<tr><td><label class="pick"><input type="checkbox" name="program" value="${esc(id)}"${S.solve.chosen.has(id) ? " checked" : ""}><span><b>${t(`place.${id}`)}</b><span class="muted">${t(id.startsWith("browser_") ? "place_note.browser" : `place_note.${id}`)}${
  open ? ` ${t("solve.closes", { name: plain("value.these", { text: open }) })}` : ""}${admin && !S.solve.is_admin ? ` ${t("solve.admin_only")}` : ""}</span></span></label></td><td class="num">${state(size)}</td></tr>`;
const cleanView = ({ programs, chosen }) => (!programs.length ? `<p>${t("solve.nothing_to_clean")}</p><div class="acts">${leave()}</div>`
  : `<h2>${t("solve.choose_places")}</h2><p>${t("solve.choose_places_text")}</p>${["free", "lose"].map((group) => {
    const rows = programs.filter((p) => p.group === group);
    return rows.length ? `<table class="tight places">${heads([`solve.group_${group}`, "solve.size"])}<tbody>${rows.map(placeRow).join("")}</tbody></table>` : "";
  }).join("")}<div class="acts">${button("lookPrograms", "solve.next", { main: true, disabled: !chosen.size })}${button("leaveSolve", "solve.cancel")}</div>`);
const chooseView = ({ fix, programs, chosen, is_admin: isAdmin }) => (fix === "windows_disk" ? cleanView(S.solve) : !programs.length ? `<p>${t("solve.no_programs")}</p><div class="acts">${leave()}</div>`
  : `<h2>${t("solve.choose")}</h2><p>${t("solve.choose_text")}</p><ul class="programs">${programs.map(({ id, name, admin }) =>
    `<li><label class="pick"><input type="checkbox" name="program" value="${esc(id)}"${chosen.has(id) ? " checked" : ""}><span>${esc(name)}${admin && !isAdmin ? ` <span class="muted">${t("solve.admin_only")}</span>` : ""}</span></label></li>`).join("")}</ul>
    <div class="acts">${button("lookPrograms", "solve.next", { main: true, disabled: !chosen.size })}${button("leaveSolve", "solve.cancel")}</div>`);
const planView = ({ plan, phase }) => `<h2>${t("solve.preview")}</h2>${changeTable(plan.changes)}
    ${plan.one_by_one ? `<p>${t("solve.one_by_one")}</p>` : ""}${plan.undo ? "" : `<p>${t(plan.lost ? "solve.undo_never" : plan.undoable ? "solve.undo_yes" : "solve.undo_not_needed")}</p>`}
    ${plan.practice ? `<p class="hint">${t("solve.practice")}</p>` : ""}
    ${plan.needs_admin && !plan.practice ? `<p class="hint">${t(plan.undo ? "solve.needs_admin_undo" : "solve.needs_admin")}</p><div class="acts">${button("restartAsAdmin", "scan.restart_admin", { main: true })}${button("leaveSolve", "solve.cancel")}</div>`
    : phase === "ask" ? `<section class="ask" role="alertdialog" aria-labelledby="ask" aria-describedby="ask_text"><h2 id="ask">${t(plan.undo ? "solve.ask_undo" : "solve.ask")}</h2><p id="ask_text">${plan.lost ? `<b>${t("solve.undo_never")}</b> ` : ""}${t("solve.ask_text")}</p>
      <div class="acts">${button("notYet", "solve.no", { main: true })}${button("applySolution", plan.undo ? "solve.yes_undo" : "solve.yes")}</div></section>`
    : phase === "preview" ? `<div class="acts">${button("askSolve", plan.undo ? "solve.undo" : "solve.apply", { main: true })}${button("leaveSolve", "solve.cancel")}</div>`
    : `<p class="wait muted" role="status">${t(`solve.step_${stepNow()}`)}…</p>`}`;
const doneView = ({ answer, plan }) => {
  if (!answer.ok) return `<p class="hint" role="status">${esc(answer.reason)}</p><div class="acts">${leave()}</div>`;
  const { result, check, reason, undo, made, warning, recovered, free } = answer;
  const final = ["not_solved", "failed"].includes(result) && plan && !plan.undo && !plan.undoable;
  return `<section class="cause">${outcome(result)}<h2>${t(`outcome.${result}`)}</h2><p role="status">${t(`outcome.${result}_${final ? "final" : "text"}`)}</p>${recovered ? `<p><b>${t("solve.recovered")}: ${state(recovered)}</b></p>${free ? `<p>${t("solve.free_space", { before: plain(...free[0]), after: plain(...free[1]) })}</p>` : ""}<p class="muted">${t("solve.recovered_note")}</p>` : ""}${reason ? `<p class="hint">${esc(reason)}</p>` : ""}
    ${check ? `<h3>${t("solve.check_now")}</h3><p>${t(`check.${check.name}`)}: ${t(`data.${check.data}`, check.values)}</p>` : ""}${warning ? `<p class="hint">${esc(warning)}</p>` : ""}</section>
    ${plan ? changeTable(plan.changes, true, made) : ""}
    <div class="acts">${leave()}${S.solve.from === "results" && result !== "practice" ? button("scan", "solve.scan_again") : ""}${undo ? `<button class="btn" data-do="undoSolution" value="${esc(undo)}">${t("solve.undo")}</button>` : ""}</div>`;
};
const solveView = () => ({ looking: () => `<p class="wait muted" role="status">${t("solve.looking")}</p>`, choose: chooseView, done: doneView }[S.solve.phase] || planView)(S.solve);
/* Python looks at how the PC is now, which may take some seconds. */
const openSolve = async (from, fix, prepare) => {
  const mine = S.solve = { from, fix, phase: "looking", step: 0 };
  go("solve");
  const plan = await prepare();
  if (S.solve !== mine || S.screen !== "solve") return;
  if (!plan.ok) Object.assign(mine, { phase: "done", answer: plan });
  else if (plan.programs) Object.assign(mine, { phase: "choose", programs: plan.programs, is_admin: plan.is_admin, chosen: new Set() });
  else Object.assign(mine, { phase: "preview", plan });
  draw(false);
};
/* What a solution changed. The one that was left half done has its own notice on Home. */
const undoButton = ({ id, undoable }) => (undoable ? `<button class="btn" data-do="undoSolution" value="${esc(id)}">${t("solve.undo")}</button>` : "");
const operation = (o) => `<section class="operation"><div class="head"><div><h2>${t(`fix.${o.fix}`)}</h2><p class="muted">${esc(o.date)}${o.undo_date ? ` · ${t("solve.undone_on", { date: o.undo_date })}` : ""}</p></div>${outcome(o.outcome)}${undoButton(o)}</div>
  ${changeTable(o.changes, true, o.made)}${o.recovered ? `<p>${t("solve.recovered")}: ${state(o.recovered)}</p>` : ""}${o.replaced ? `<p class="muted">${t("solve.undo_newer")}</p>` : ""}</section>`;
const unfinished = () => S.home.unfinished.map((o) => `<section class="admin unfinished"><div><b>${t("solve.unfinished_title")}: ${t(`fix.${o.fix}`)}</b><p>${esc(o.date)}. ${t(o.undoable ? "solve.unfinished_text" : "solve.unfinished_final")}</p></div>
  ${o.undoable ? `<button class="btn" data-do="undoSolution" value="${esc(o.id)}">${t("solve.back")}</button>` : ""}<button class="btn" data-do="keepUnfinished" value="${esc(o.attempt)}">${t("solve.keep")}</button></section>`).join("");
const solutionsSwitch = () => `<section class="group">${radios("solutions", "solve.switch", Object.fromEntries(["on", "practice", "off"].map((name) => [name, t(`solve.switch_${name}`)])), S.options.solutions)}
  <p class="muted">${t("solve.switch_note")}</p><p>${link("history", "solve.history")}</p></section>`;

/* Device info. The network addresses and the serial number arrive only when the technician asks for it. */
const PERSONAL = ["device.ip", "device.mac", "device.serial"];
const factRow = ({ name, data, values, status }) => `<tr><th scope="row">${t(name)}</th><td>${t(data, values)}</td><td>${status ? badge(status, t(`status.${status}`)) : ""}</td></tr>`;
const factTable = (facts) => `<table class="tight facts-table"><tbody>${facts.map(factRow).join("")}</tbody></table>`;
/* The advanced part arrives little by little, below the rest. */
const isAdvanced = () => S.home.level === "advanced";
const advancedFacts = () => (S.advanced?.groups || []).map(({ title, facts }) => `<section class="facts-group"><h2>${t(title)}</h2>${factTable(facts)}</section>`).join("")
  + (S.advanced?.running ? `<p class="wait muted" role="status">${t("device.reading", { name: plain(`check.${S.advanced.current}`) })} ${left(S.advanced)}</p>` : "");
const deviceSheet = () => (S.sheet ? `${factTable(S.sheet.facts)}${isAdvanced() ? `<div id="advanced">${advancedFacts()}</div>` : ""}`
  : `<p class="wait muted" id="doing" role="status">${t("home.reading")}</p>`);
const personal = () => `<section><h2>${t("device.personal")}</h2><dl>${(S.personal || PERSONAL.map((name) => ({ name, data: "device.hidden", values: {} })))
  .map(({ name, data, values }) => line(t(name), t(data, values))).join("")}</dl>
  ${button(S.personal ? "hidePersonal" : "showPersonal", S.personal ? "device.hide" : "device.show")}
  <p class="${S.personal ? "hint" : "muted"}">${t(S.personal ? "device.personal_shown" : "device.personal_note")}</p></section>`;

/* Settings. S.typed has what is written in each field, also when it is wrong and was not saved.
   S.wrong has the fields with an error. A change is saved at once and the page is not drawn
   again, so the next field keeps its cursor. */
const BAD = { disk_percent: "options.bad_free", disk_gb: "options.bad_free_gb", memory: "options.bad_used", processor: "options.bad_used", server: "options.bad_server", site: "options.bad_site" };
const badText = (key) => (S.wrong.has(key) ? plain(BAD[key.split(".")[0]]) : "");
const field = (name, key, n, value, label) => `<input class="field" name="${name}" data-key="${key}" data-n="${n}" value="${esc(value)}" aria-label="${label}" aria-describedby="${key}" aria-invalid="${S.wrong.has(key)}" autocomplete="off" spellcheck="false">`;
const wrong = (key) => `<small class="wrong" id="${key}" role="alert">${esc(badText(key))}</small>`;
const limitRow = ([name, pair]) => `<tr><td>${t(`tech.limit_${name}`)}${wrong(name)}</td>${["warning", "critical"].map((status, n) =>
  `<td>${field("limit", name, n, pair[n], `${t(`tech.limit_${name}`)}, ${t(`status.${status}`)}`)}</td>`).join("")}</tr>`;
const list = (kind, heading, note, values) => `<section class="group"><h2>${t(heading)}</h2><p class="muted">${t(note)}</p>${values.map((value, n) =>
  field(kind, `${kind}.${n}`, n, value, t(`options.${kind}`, { n: n + 1 })) + wrong(`${kind}.${n}`)).join("")}</section>`;
const resetTests = () => (S.resetting
  ? `<section class="ask" role="alertdialog" aria-labelledby="ask" aria-describedby="ask_text"><h2 id="ask">${t("options.reset_title")}</h2><p id="ask_text">${t("options.reset_text")}</p>
    <div class="acts">${button("keepTests", "options.reset_no", { main: true })}${button("resetTests", "options.reset_yes")}</div></section>`
  : button("askReset", "options.reset"));
const readOptions = async () => {
  const o = S.options = await api.options();
  const lines = (values, most) => Array.from({ length: most }, (_, n) => values[n] || "");
  S.wrong = new Set();
  S.typed = { limits: o.limits, server: lines(o.servers, o.max_servers), site: lines(o.sites, o.max_sites) };
};
const settle = (keys, typed, r) => {
  keys.forEach((k) => S.wrong.delete(k));
  if (r.wrong !== undefined) S.wrong.add(keys[r.wrong]);
  /* What was saved is shown as it was understood, except where someone is writing. */
  if (r.clean) typed.splice(0, typed.length, ...r.clean);
  if (S.screen !== "settings") return;
  for (const input of root.querySelectorAll(".field")) {
    if (!keys.includes(input.dataset.key)) continue;
    input.setAttribute("aria-invalid", S.wrong.has(input.dataset.key));
    document.getElementById(input.dataset.key).textContent = badText(input.dataset.key);
    if (r.clean && input !== document.activeElement) input.value = r.clean[input.dataset.n];
  }
  document.getElementById("kept").textContent = r.ok ? plain("tech.tests_saved") : "";
  if (r.reason) say(plain("settings.not_saved", { reason: r.reason }), true);
};
const folderAnswer = async (r) => {
  if (r.folder_error) return say(plain("options.folder_error", { reason: r.folder_error }), true);
  if (!r.changed) return;
  S.options = await api.options();
  S.blocked = false;
  if (r.ok) say(plain("tech.folder_saved", { folder: S.options.folder }));
  else say(plain("settings.not_saved", { reason: r.reason }), true);
};

/* Which document to make of the last scan. S.doc has what was chosen, and Python checks it again. */
const KINDS = ["pc", "technical", "customer", "ai", "compare"];
const FORMATS = { pc: ["html"], technical: ["html", "md", "json"], customer: ["html", "md"], ai: ["md"], compare: ["html", "md"] };
const documentOptions = () => {
  const { kind, format, number, notes, sheet } = S.doc, forms = FORMATS[kind];
  const texts = Object.fromEntries(KINDS.map((name) => [name, `<span>${t(`reports.${name}`)}</span>`]));
  const signed = ["technical", "customer"].includes(kind);
  return `<section>${radios("kind", "reports.kind", texts, kind)}<p class="muted">${t(`reports.${kind}_note`)}</p></section>
    ${forms.length > 1 ? `<section>${radios("format", "reports.format", Object.fromEntries(forms.map((name) => [name, t(`reports.${name}`)])), format)}</section>` : ""}
    <section>${signed ? `<label class="over">${t("reports.case")}<input class="field" name="case" value="${esc(number)}" maxlength="40" autocomplete="off" spellcheck="false"></label>
      <label class="over">${t("reports.notes")}<textarea class="field" name="notes" rows="3" maxlength="2000" placeholder="${t("reports.notes_hint")}">${esc(notes)}</textarea></label>` : ""}
    ${kind === "technical" && !S.result.received ? `<label class="agree names"><input type="checkbox" name="sheet" value="sheet"${sheet ? " checked" : ""}>${t("reports.sheet")}</label>` : ""}
    ${kind === "ai" || S.result.nameless ? "" : hideNames()}${kind === "ai" ? button("copyText", "reports.copy_text") : ""}
    ${kind === "compare" && S.preview ? button("compareWith", "reports.choose_other") : ""}${button("ticket", "reports.ticket")}</section>`;
};
const wanted = () => ({ kind: S.doc.kind, format: S.doc.format, case: S.doc.number, notes: S.doc.notes, sheet: S.doc.sheet });
const newDocument = () => { S.doc = { kind: "pc", format: "html", number: S.result.case, notes: "", sheet: false }; };
/* A slow answer must not replace the one of a later choice. */
const preview = async () => {
  const request = S.previewRequest = {};
  const page = await api.preview(wanted());
  if (S.previewRequest !== request) return false;
  S.preview = page;
  return true;
};
/* Only the page changes, so the click that ended the writing still finds its button. */
const written = async () => { if (await preview() && S.screen === "reports") root.querySelector("iframe").srcdoc = S.preview; };
const changed = async () => { S.message = null; if (await preview() && S.screen === "reports") draw(false); };

const UPDATES = { new: "options.update_new", current: "options.update_current", none: "options.update_none", failed: "options.update_failed" };
const newer = () => `<section class="group"><h2>${t("options.updates")}</h2><p class="muted">${t("options.updates_note")}</p><p role="status">${
  S.looking ? t("options.looking") : S.update ? t(UPDATES[S.update.answer], { version: S.update.version, now: boot.version }) : ""}</p>
  <div class="acts">${button("look", "options.look", { disabled: S.looking })}${S.update?.answer === "new" ? button("releases", "options.open_page") : ""}</div></section>`;
const move = () => `<section class="group"><h2>${t("options.move")}</h2><p class="muted">${t("options.move_note")}</p>
  <div class="acts">${button("exportSettings", "options.export")}${button("importSettings", "options.import")}</div></section>`;

const TECH_SCREENS = {
  home: () => ({ main: `${bar("home.title", button("openReport", "reports.open_client") + button("scan", "home.menu_scan", { main: true }))}
    ${unfinished()}<div class="split"><div><table>${heads(["home.symptom", "home.checks", "home.time", "home.level"])}<tbody>${S.home.symptoms.map(symptomRow).join("")}</tbody></table>${message()}</div>
    <aside class="info"><section><h2>${t("home.last")}</h2>${lastReport(S.home.last)}</section>
    <section><h2>${t("home.this_pc")}</h2><div id="pc">${thisPc()}</div>${link("device", "home.open_device")}</section>
    ${S.home.can_clean ? `<section><h2>${t("solve.clean_title")}</h2><p class="muted">${t("solve.clean_note")}</p>${link("cleanDisk", "solve.clean_button")}</section>` : ""}</aside></div>` }),

  scan: () => ({ main: `${bar("home.menu_scan", `<p id="time" role="status">${estimate()}</p>${button("start", "scan.start", { main: true, disabled: !S.picks.size })}`)}
    <div class="tools"><div class="find">${icon("E721")}<input type="search" name="find" placeholder="${t("scan.search")}" aria-label="${t("scan.search")}" value="${esc(S.query)}"></div>${levels()}</div>
    ${deepNote()}${needsAdmin()}${message()}
    <div class="choices" id="choices">${choices()}</div>` }),

  scanning: () => {
    const p = { ...S.progress, done: S.progress.checks.length };
    const ask = `<section class="ask" role="alertdialog" aria-labelledby="ask" aria-describedby="ask_text"><h2 id="ask">${t("scan.stop_title")}</h2><p id="ask_text">${t("scan.stop_text")}</p>
      <div class="acts">${button("keep", "scan.keep", { main: true })}${button("stop", "scan.stop")}</div></section>`;
    return { main: `${bar(symptomKey(S.symptom), button("cancel", "scanning.cancel", { disabled: S.asking }))}
    <div class="split half">${checkList()}<div class="detail">${S.asking ? ask : ""}<section>${progress(p)}</section>${scanLog()}</div></div>` };
  },

  results: () => ({ main: `${bar(symptomKey(S.result.symptom), `<div class="counts">${counts()}</div>${button("scan", "home.menu_scan", { main: true })}`)}
    <div class="split half">${checkList()}<div class="detail"><section>${S.result.received ? `<p class="hint">${t("reports.arrived", { date: S.result.date })}</p>` : ""}${who()}<p>${summary(S.result)}</p>${link("reports", "reports.view")}${programError()}${message()}</section>
      ${S.found ? causes() + extras() : `<p class="muted" role="status">${t("root.looking")}</p>`}${scanLog()}</div></div>` }),
  problem: () => ({ main: `<div class="body">${problemView()}</div>` }),
  faults: () => ({ main: `<div class="body">${faultsView()}</div>` }),

  solve: () => ({ main: `${bar(`fix.${S.solve.fix}`)}<div class="split half"><div>${solveSteps()}</div><div class="detail">${solveView()}${message()}</div></div>` }),
  history: () => ({ main: `${bar("solve.history")}<div class="body operations"><p class="muted">${t(S.history.length ? "solve.history_lead" : "solve.history_empty")}</p>${message()}${S.history.map(operation).join("")}</div>` }),

  device: () => ({ main: `${bar("device.title", `${S.sheet ? `<p class="muted">${t("device.taken", { date: S.sheet.date })}</p>` : ""}${button("refresh", "device.refresh", { icon: ICON.retry, disabled: !S.sheet || S.readingAdvanced })}`)}
    <div class="split"><div>${deviceSheet()}</div><aside class="info">${personal()}${message()}</aside></div>` }),

  /* The document opens in its own frame, without permission to run anything. */
  reports: () => ({ main: S.result ? `${bar("home.menu_reports", `${button("results", "reports.results")}${button("openReport", "reports.open_client")}${button("folder", "reports.open_folder")}${button("save", "done.save", { main: true, disabled: !S.preview })}`)}
    <div class="split wider"><div class="paper">${message()}${S.blocked ? button("chooseFolder", "reports.other_folder") : ""}
    ${S.preview ? `<iframe sandbox="" title="${t(`reports.${S.doc.kind}`)}" srcdoc="${esc(S.preview)}"></iframe>` : `<div><p>${t("reports.no_other")}</p><div class="acts">${button("compareWith", "reports.choose_other", { main: true })}</div></div>`}</div>
    <aside class="info">${documentOptions()}</aside></div>`
    : `${bar("home.menu_reports", button("openReport", "reports.open_client") + button("scan", "home.menu_scan", { main: true }))}<div class="body"><p>${t("reports.none")}</p><p class="muted">${t("reports.none_note")}</p>
    <div class="acts">${button("folder", "reports.open_folder")}</div>${message()}</div>` }),

  settings: () => ({ main: `${bar("settings.title", '<p class="muted" id="kept" role="status"></p>')}<div class="split even"><div class="pane">${message()}<div class="group">${language()}</div>
    <div class="group">${radios("theme", "tech.theme", { dark: t("tech.dark"), light: t("tech.light") }, boot.theme)}</div>
    <section class="group"><h2>${t("tech.reports_folder")}</h2><div class="box"><code>${esc(S.options.folder)}</code></div><div class="acts">${button("chooseFolder", "options.change")}${S.options.default_folder ? "" : button("resetFolder", "options.reset_folder")}</div></section>${solutionsSwitch()}${move()}${newer()}${about()}</div>
    <div class="pane"><section class="group"><table class="limits">${heads(["options.limits", "status.warning", "status.critical"])}<tbody>${Object.entries(S.typed.limits).map(limitRow).join("")}</tbody></table></section>
    ${list("server", "tech.dns_servers", "options.servers_note", S.typed.server)}${list("site", "tech.test_sites", "options.sites_note", S.typed.site)}${resetTests()}</div></div>` }),
};

const readPc = guard(async () => {
  S.pc = await api.this_pc();
  if (S.screen === "home") document.getElementById("pc").innerHTML = thisPc();
});
/* It says which part it is reading, and only one reading runs at a time. */
const readSheet = guard(async () => {
  if (S.reading) return;
  S.reading = true;
  S.sheet = null;
  if (S.screen === "device") draw(false);
  try {
    const answer = api.device_sheet().finally(() => { S.reading = false; });
    const tell = async () => {
      while (S.reading) {
        const name = await api.device_reading(), place = document.getElementById("doing");
        if (place && name && S.reading) place.textContent = plain("device.reading", { name: plain(name) });
        await new Promise((next) => setTimeout(next, 150));
      }
    };
    [S.sheet] = await Promise.all([answer, tell()]);
  } finally { S.reading = false; }
  if (S.screen !== "device") return;
  draw(false);
  readAdvanced();
});
/* Only in the Advanced level, and only when it is not complete yet. */
const readAdvanced = guard(async () => {
  if (S.readingAdvanced || !isAdvanced() || S.advanced?.complete) return;
  S.readingAdvanced = true;
  const refreshButton = () => { const e = root.querySelector("[data-do=refresh]"); if (e) e.disabled = !S.sheet || S.readingAdvanced; };
  refreshButton();
  try {
    S.advanced = await api.start_advanced();
    while (true) {
      const place = document.getElementById("advanced");
      if (place) place.innerHTML = advancedFacts();
      if (!S.advanced.running) break;
      await new Promise((next) => setTimeout(next, 300));
      S.advanced = await api.advanced_facts();
    }
  } finally { S.readingAdvanced = false; refreshButton(); }
});
/* The results are shown at once. Asking other DNS servers or opening the own sites takes longer. */
const finished = async () => {
  const id = generation, result = S.result, progress = await api.progress();
  if (id !== generation || S.result !== result || S.screen !== "scanning") return;
  await present(result, progress);
};
const present = async (result, progress) => {
  S.progress = progress;
  S.found = S.fixes = null;
  S.open = new Set();
  newDocument();
  go("results");
  const found = await api.explain();
  const fixes = await api.solutions();
  if (S.result !== result) return; // Another scan has ended in the meantime.
  S.found = found;
  S.fixes = fixes;
  if (S.screen === "results") draw(false);
};
const show = (screen) => () => go(screen);
const newScan = (name) => { S.query = ""; choose(name); go("scan"); };

const TECH_ACTIONS = {
  scan: () => newScan(""),
  results: async () => { if (S.found) S.fixes = await api.solutions(); go("results"); },
  solve: (target) => { const key = target.value; return openSolve("results", key, () => api.prepare_solution(key)); },
  cleanDisk: () => openSolve("home", "windows_disk", () => api.prepare_cleaning()),
  lookPrograms: () => {
    const { from, fix, chosen } = S.solve, names = [...chosen];
    return openSolve(from, fix, () => (from === "home" ? api.prepare_cleaning(names) : api.prepare_solution(fix, names)));
  },
  undoSolution: (target) => {
    const known = [...S.home.unfinished, ...(S.history || [])].find((o) => o.id === target.value);
    return openSolve(S.screen === "solve" ? S.solve.from : "history", known?.fix || S.solve.fix, () => api.prepare_undo(target.value));
  },
  askSolve: () => { S.solve.phase = "ask"; draw(false); focusOn("notYet"); },
  notYet: () => { S.solve.phase = "preview"; draw(false); focusOn("askSolve"); },
  leaveSolve: () => (S.solve.from === "home" ? ACTIONS.home() : TECH_ACTIONS[S.solve.from]()),
  /* The menu waits, so the change is never left running out of sight. */
  applySolution: async () => {
    const mine = S.solve;
    mine.phase = "running";
    draw(false);
    let ended = false;
    const answer = api.apply_solution(mine.plan.token).finally(() => { ended = true; });
    const tell = async () => {
      while (!ended) {
        const step = await api.solution_step();
        if (!ended && step > mine.step) { mine.step = step; draw(false); }
        await new Promise((next) => setTimeout(next, 200));
      }
    };
    try { [mine.answer] = await Promise.all([answer, tell()]); } finally { mine.phase = "done"; }
    draw(false);
    root.querySelector("h1").focus();
  },
  history: async () => { S.history = await api.history(); go("history"); },
  keepUnfinished: async (target) => {
    const r = await api.keep_unfinished(target.value);
    S.home = await api.home();
    if (r.ok) draw(false);
    else say(r.reason, true);
  },
  device: () => { S.personalRequest = S.personal = null; go("device"); if (S.sheet) readAdvanced(); else readSheet(); },
  refresh: () => { S.personalRequest = S.personal = S.advanced = null; readSheet(); },
  showPersonal: async () => {
    const request = S.personalRequest = {};
    const facts = await api.personal_data();
    if (S.screen !== "device" || S.personalRequest !== request) return;
    S.personal = facts;
    draw(false);
    focusOn("hidePersonal");
  },
  hidePersonal: () => { S.personalRequest = S.personal = null; draw(false); focusOn("showPersonal"); },
  reports: async () => { S.blocked = false; if (!S.result || await preview()) go("reports"); },
  openReport: async () => {
    const r = await api.open_report();
    if (!r.ok) return say(r.reason, true);
    if (!r.changed) return;
    generation++;
    const result = S.result = await api.result();
    await present(result, await api.progress());
  },
  compareWith: async () => { const r = await api.compare_with(); if (!r.ok) say(r.reason, true); else if (r.changed) await changed(); },
  ticket: async () => copy(await api.ticket(wanted()), "reports.ticket_copied"),
  copyText: async () => copy(await api.document_text(wanted()), "reports.text_copied"),
  save: async () => {
    const r = await api.save_document(wanted());
    S.blocked = !r.ok;
    if (saved(r)) say(plain("done.saved", { path: `${r.folder}\\${r.name}` }));
  },
  exportSettings: async () => { const r = await api.export_settings(); say(r.ok ? plain("options.exported", { path: r.path }) : plain("done.save_error", { reason: r.reason }), !r.ok); },
  importSettings: async () => {
    const r = await api.import_settings();
    if (r.import_error) return say(plain("options.import_error", { reason: r.import_error }), true);
    if (!r.changed) return;
    boot.language = r.language;
    boot.theme = document.documentElement.dataset.theme = r.theme;
    S.home = await api.home();
    await readOptions();
    say(r.ok ? plain("options.imported") : plain("settings.not_saved", { reason: r.reason }), !r.ok);
  },
  look: async () => {
    S.looking = true;
    draw(false);
    try { S.update = await api.look_for_updates(); } finally { S.looking = false; }
    if (S.screen === "settings") { draw(false); focusOn("look"); }
  },
  releases: async () => { const r = await api.open_releases(); if (!r.ok) say(r.reason, true); },
  chooseFolder: async () => folderAnswer(await api.choose_folder()),
  resetFolder: async () => folderAnswer(await api.reset_folder()),
  /* A value that was not saved is still there, with its error. */
  settings: async () => { if (!S.wrong?.size) await readOptions(); S.resetting = false; go("settings"); },
  askReset: () => { S.resetting = true; draw(false); focusOn("keepTests"); },
  keepTests: () => { S.resetting = false; draw(false); focusOn("askReset"); },
  resetTests: async () => {
    const r = await api.reset_tests();
    await readOptions();
    S.home = await api.home();
    S.resetting = false;
    say(r.ok ? plain("tech.tests_saved") : plain("settings.not_saved", { reason: r.reason }), !r.ok);
    focusOn("askReset");
  },
  /* When Windows says yes, this window closes by itself. */
  restartAsAdmin: async () => { if (!await api.restart_as_admin()) say(plain("scan.admin_declined"), true); },
  pick: (target) => newScan(target.value),
  clear: () => { S.query = root.querySelector("[name=find]").value = ""; refresh(); root.querySelector("[name=find]").focus(); },
  start: async () => { S.asking = false; S.result = null; await follow(await api.start_checks(S.symptom, [...S.picks])); },
  cancel: () => { S.asking = true; draw(false); focusOn("keep"); },
  keep: () => { S.asking = false; draw(false); focusOn("cancel"); },
  stop: stopScan,
  back: () => go(S.screen === "faults" ? S.backFaults : S.back),
  copyCommand: async (target) => {
    try { await navigator.clipboard.writeText(target.previousElementSibling.textContent); } catch { return say(plain("app.copy_error"), true); }
    const text = target.querySelector("span");
    text.textContent = plain("root.copied");
    setTimeout(() => { text.textContent = plain("failure.copy"); }, 2000);
  },
  openLast: async () => {
    const r = await api.open_last();
    if (r.ok) return;
    S.home = await api.home(); // The file may have been deleted while Home was open.
    say(r.reason || plain("home.report_gone"), true);
  },
};

const saveList = (kind, save) => async (field) => {
  const typed = S.typed[kind];
  typed[field.dataset.n] = field.value;
  settle(typed.map((_, n) => `${kind}.${n}`), typed, await save([...typed]));
};

/* The level and the mode decide which checks can be chosen. */
const switched = async (field, save) => {
  const r = await save(field.value);
  S.home = await api.home();
  if (symptomOf(S.symptom)) choose(S.symptom);
  else S.home.modules.filter((m) => !usable(m)).forEach((m) => S.picks.delete(m.name));
  if (!S.picks.size) S.symptom = "";
  S.message = null;
  draw(false);
  if (!r.ok) say(plain("settings.not_saved", { reason: r.reason }), true);
};

const TECH_CHANGES = {
  program: (field) => { S.solve.chosen[field.checked ? "add" : "delete"](field.value); root.querySelector("[data-do=lookPrograms]").disabled = !S.solve.chosen.size; },
  solutions: async (field) => {
    S.options.solutions = field.value;
    const r = await api.set_solutions(field.value);
    if (!r.ok) say(plain("settings.not_saved", { reason: r.reason }), true);
  },
  limit: async (field) => {
    const { key, n } = field.dataset, typed = S.typed.limits[key];
    typed[n] = field.value;
    settle([key], typed, await api.set_limit(key, typed.map(String)));
  },
  server: saveList("server", (texts) => api.set_servers(texts)),
  site: async (field) => {
    await saveList("site", (texts) => api.set_sites(texts))(field);
    S.home = await api.home(); // Own sites add time to the scan.
  },
  kind: async (field) => { S.doc.kind = field.value; S.doc.format = FORMATS[field.value][0]; await changed(); },
  format: async (field) => { S.doc.format = field.value; await changed(); },
  sheet: async (field) => { S.doc.sheet = field.checked; await changed(); },
  case: async (field) => { S.doc.number = field.value; await written(); },
  notes: async (field) => { S.doc.notes = field.value; await written(); },
  symptom: (field) => { choose(field.value); refresh(); },
  level: (field) => switched(field, (value) => api.set_level(value)),
  mode: (field) => switched(field, (value) => api.set_mode(value)),
  module: (field) => { toggle(field.value, field.checked); refresh(); },
  theme: async (field) => {
    boot.theme = document.documentElement.dataset.theme = field.value;
    const r = await api.set_theme(field.value);
    draw(false);
    if (!r.ok) say(plain("settings.not_saved", { reason: r.reason }), true);
  },
};

root.addEventListener("input", guard(async ({ target }) => { if (target.name === "find") { S.query = target.value; refresh(); } }));
root.addEventListener("toggle", ({ target }) => S.open?.[target.open ? "add" : "delete"](target.dataset.name), true);
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  if (running() && S.asking) TECH_ACTIONS.keep();
  if (S.screen === "settings" && S.resetting) TECH_ACTIONS.keepTests();
  if (S.screen === "solve" && S.solve.phase === "ask") TECH_ACTIONS.notYet();
});

/* The menu waits while there is a scan, so none is left running out of sight. */
const solving = () => S.screen === "solve" && S.solve.phase === "running";
const fromHistory = () => S.screen === "history" || (S.screen === "solve" && S.solve.from === "history");
const inScan = () => ["scan", "scanning", "results", "problem", "solve"].includes(S.screen) && !fromHistory() && !fromHome();
const fromHome = () => S.screen === "solve" && S.solve.from === "home";

/* The first run and the failure notice look like the client's: nothing else to do there. */
const dense = (view) => `<div class="console"><div class="side">${brand()}<nav aria-label="${t("home.menu")}">${MENU.map(([name, code]) =>
  `<button data-do="${name}"${S.screen === name || (name === "scan" && inScan()) || (name === "home" && fromHome()) || (name === "settings" && (S.screen === "faults" || fromHistory())) ? ' aria-current="page"' : ""}${running() || solving() ? " disabled" : ""}>${icon(code)}${t(`home.menu_${name}`)}</button>`).join("")}</nav>
  <footer>${t("mode.title")}: ${t(`mode.${S.home.mode}`)}<br>${t("home.level")}: ${t(`home.${S.home.level}`)}<br>${S.home.admin ? `${t("home.admin")}<br>` : ""}${esc(boot.languages[boot.language])}, v${esc(boot.version)}</footer></div><main>${view.main}</main></div>`;

launch({
  home: async () => { S.home = await api.home(); go("home"); if (!S.pc) readPc(); },
  frame: (view) => (S.screen === "first" || S.screen === "failure" ? `<div class="wide">${wide(view)}</div>` : dense(view)),
  drawn: () => root.querySelector("table .now")?.scrollIntoView({ block: "nearest" }),
  finished,
  /* Only the figures change, so the page keeps its place. */
  moved: () => {
    const place = document.getElementById("part");
    if (place) place.innerHTML = part(); // Between two checks there is none.
    document.getElementById("left").innerHTML = left(S.progress);
  },
  renamed: preview,
  reads: "solve.first",
  screens: TECH_SCREENS,
  actions: TECH_ACTIONS,
  changes: TECH_CHANGES,
});
