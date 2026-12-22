"use strict";
/* Window of the technician edition (design A3). The client edition does not include it. */

const MENU = [["home", "E80F"], ["scan", "E768"], ["device", "E977"], ["reports", "E8A5"], ["settings", "E713"]];
/* How each line of "This PC" is written, by the name of its fact. */
const PC = {
  "device.system": (v) => ["home.system", {}, esc(v.name.replace(/^Microsoft /, ""))],
  "check.memory": (v) => ["home.memory", {}, t("home.gb", { n: v.size })],
  "check.windows_disk": (v) => ["home.disk", { drive: v.drive }, t("home.used", { n: 100 - v.n })],
  "device.restart": (v) => ["home.restarted", {}, v.days === 0 ? t("home.today") : v.days === 1 ? t("home.day") : t("home.days", { n: v.days })],
};
const PC_NAMES = { "device.system": "home.system", "check.memory": "home.memory", "check.windows_disk": "check.windows_disk", "device.restart": "home.restarted" };

const symptomKey = (name) => ({ full: "home.full_name", manual: "scan.manual" }[name] || `symptom.${name}`);
const bar = (key, action = "") => `<div class="top">${title(key)}${action}</div>`;
const line = (name, value) => `<dt>${name}</dt><dd>${value}</dd>`;
/* The button itself says that it was copied, so the page does not move. */
const command = (text) => `<div class="box"><code>${esc(text)}</code><button class="btn" data-do="copyCommand" aria-live="polite">${icon("E8C8")}<span>${t("failure.copy")}</span></button></div>`;
const badge = (status, text) => `<span class="badge ${status}">${icon(ICON[status])}${text}</span>`;

const heads = (keys) => `<thead><tr>${keys.map((key) => `<th scope="col">${t(key)}</th>`).join("")}</tr></thead>`;

const symptomRow = ({ name, steps, seconds }) => {
  const text = `<b>${t(symptomKey(name))}</b><span class="muted">${t(`home.${name}`)}</span>`;
  return steps.length
    ? `<tr><td><button class="pick" data-do="pick" value="${name}">${text}</button></td><td class="num">${steps.length}</td><td class="num">${t("home.seconds", { n: seconds })}</td><td>${t("home.basic")}</td></tr>`
    : `<tr class="off"><td>${text}</td><td colspan="3">${t("home.not_available")}</td></tr>`;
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
    if (fact.skipped) return line(t(PC_NAMES[fact.name]), `<span class="muted">${t(fact.data)}</span>`);
    const [key, values, html] = PC[fact.name](fact.values);
    return line(t(key, values), html);
  });
  lines.splice(1, 0, line(t("home.name"), t("device.hidden")));
  return `<dl>${lines.join("")}</dl>`;
};

/* New scan. S.symptom is the symptom chosen, or "manual" after choosing checks by hand.
   S.picks has the names of the checks that will run. */
const module = (name) => S.home.modules.find((m) => m.name === name);
const symptomOf = (name) => S.home.symptoms.find((s) => s.name === name);
const choose = (name) => { S.symptom = name; S.picks = new Set(symptomOf(name)?.steps); };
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
  return t("scan.total", { n: S.picks.size, seconds: symptomOf(S.symptom)?.seconds ?? sum() });
};

/* The search ignores accents and capital letters, and every word must appear. */
const simple = (text) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
const matches = (...keys) => {
  const text = simple(keys.map((key) => plain(key)).join(" "));
  return simple(S.query).split(/\s+/).every((word) => text.includes(word));
};

const symptomChoice = ({ name, steps, seconds }) => {
  const text = `<span><b>${t(symptomKey(name))}</b><span class="muted">${t(`home.${name}`)}</span></span>`;
  return steps.length
    ? `<tr><td><label class="pick"><input type="radio" name="symptom" value="${name}"${S.symptom === name ? " checked" : ""}>${text}</label></td><td class="num">${t("home.seconds", { n: seconds })}</td></tr>`
    : `<tr class="off"><td><div class="pick"><input type="radio" disabled aria-label="${t(symptomKey(name))}">${text}</div></td><td>${t("home.not_available")}</td></tr>`;
};
const moduleChoice = ({ name, cost }) => `<tr><td><label class="pick"><input type="checkbox" name="module" value="${name}"${S.picks.has(name) ? " checked" : ""}>${t(`check.${name}`)}</label></td><td>${t("home.basic")}</td><td>${t(`scan.${cost}`)}</td></tr>`;

const choices = () => {
  const symptoms = S.home.symptoms.filter(({ name }) => matches(symptomKey(name), `home.${name}`, ...(name === "full" ? [] : [`symptom.${name}_text`])));
  const group = (layer, key, note = "") => {
    const rows = S.home.modules.filter((m) => m.layer === layer && matches(`check.${m.name}`, `doing.${m.name}`, key));
    return rows.length ? `<tr class="sub"><th colspan="3" scope="rowgroup"><b>${t(key)}</b>${note}</th></tr>${rows.map(moduleChoice).join("")}` : "";
  };
  const modules = group(false, "home.this_pc") + group(true, "scan.network", ` ${t("scan.order")}`);
  if (!symptoms.length && !modules) return `<div class="none" role="status"><p>${t("scan.none", { query: S.query.trim() })}</p>${link("clear", "scan.clear")}</div>`;
  return `<div>${symptoms.length ? `<table>${heads(["home.symptom", "home.time"])}<tbody>${symptoms.map(symptomChoice).join("")}</tbody></table>` : ""}</div>
    <div>${modules ? `<table class="tight">${heads(["scan.by_hand", "home.level", "scan.cost"])}<tbody>${modules}</tbody></table>` : ""}</div>`;
};
/* Only what depends on the choice, so the search keeps its cursor and the list its place. */
const refresh = () => {
  const active = document.activeElement?.value;
  document.getElementById("time").innerHTML = estimate();
  root.querySelector("[data-do=start]").disabled = !S.picks.size;
  document.getElementById("choices").innerHTML = choices();
  if (document.activeElement === document.body) focusOn(active);
};

/* Scanning and results: the same list, with what each check found so far. */
const running = () => S.screen === "scanning";
const checkRow = (name, n) => {
  const check = S.progress.checks[n], now = running() && n === S.progress.checks.length;
  const state = check ? badge(check.status, t(`status.${check.status}`)) : now ? `<span class="badge testing">${t("scan.testing")}</span>`
    : running() ? `<span class="muted">${t("scan.waiting")}</span>` : badge("not_tested", t("status.not_tested"));
  const found = running() ? [] : S.found?.causes || []; // While scanning, S.found is of the scan before.
  const consequence = found.some((c) => c.consequences.includes(name));
  const main = found[0]?.check === name && check?.status !== "ok"; // An own site can fail with the web layer OK.
  const data = check ? t(`data.${check.data}`, check.values) + (consequence ? `, ${t("root.consequence")}` : "") : now ? t(`doing.${name}`) : running() ? "" : t("scan.not_reached");
  return `<tr${now ? ' class="now" aria-current="step"' : main ? ' class="now"' : ""}><td><b>${n + 1}. ${t(`check.${name}`)}</b><span class="muted">${data}</span></td><td>${state}</td></tr>`;
};
const checkList = () => `<div><table>${heads(["report.check", "scan.state"])}<tbody>${S.progress.steps.map(checkRow).join("")}</tbody></table></div>`;
const scanLog = () => `<section><h2>${t("scan.log")}</h2><ol class="log">${S.progress.events.map((e) =>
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
  n || (complete && !S.found?.closed) ? t(n === 0 ? "done.none" : n === 1 ? "done.one" : "done.many", { n }) : "",
  S.found?.closed ? t("tech.sites_closed", { n: S.found.closed }) : "",
  skipped ? t("done.skipped", { n: skipped }) : "",
  complete || S.result.problems.length ? "" : t("scan.stopped"),
].filter(Boolean).join(" ");

/* The causes. The first is open, and each of the others opens with a click. */
const causeSteps = (cause) => `${cause.unsure ? `<p class="hint">${t("root.unsure")}</p>` : ""}<h3>${t("root.why")}</h3><p>${t(`${cause.key}.why`)}</p>
  <h3>${t("root.fix")}</h3><ol class="steps">${plain(`${cause.key}.steps`).trim().split("\n").map((step) => `<li>${esc(step)}</li>`).join("")}</ol>
  <p>${t(`${cause.key}.command`)}</p>${command(cause.command)}`;
const details = (name, heading, body) => `<details data-name="${name}"${S.open.has(name) ? " open" : ""}><summary>${heading}</summary><div>${body}</div></details>`;
const causes = () => {
  const [first, ...others] = S.found.causes;
  const advice = S.found.clean ? `root.none_${S.result.symptom}` : S.result.to_review && !S.result.complete && !first ? "root.stopped_early" : "";
  return `${S.found.unsettled ? `<p class="hint">${t("root.unsettled")}</p>` : ""}${advice ? `<p>${t(advice)}</p>` : ""}
    ${first ? `<section class="cause">${badge(first.status, t(first.layer ? "root.title" : "root.main"))}<h2>${t(`${first.key}.title`)}</h2>${causeSteps(first)}</section>` : ""}
    ${others.length ? `<section><h2>${t("root.others")}</h2>${others.map((c) => details(c.key, `${badge(c.status, t(`status.${c.status}`))}<b>${t(`${c.key}.title`)}</b>`, causeSteps(c))).join("")}</section>` : ""}
    ${S.found.mechanical ? `<p class="hint">${t("root.mechanical")}</p>` : ""}`;
};

/* Only on screen: names of servers, sites and programs never reach the report. */
const pairs = (key, rows, note = "") => `<section><h2>${t(key)}</h2>${rows.length ? `<dl class="pairs">${rows.map(([name, html]) => line(esc(name), html)).join("")}</dl>` : `<p class="muted">${t("tech.top_none")}</p>`}${note}</section>`;
const answer = (good, key) => `<span class="st ${good ? "ok" : "warning"}">${icon(ICON[good ? "ok" : "warning"])}${t(key)}</span>`;
const amount = (key) => ([name, value]) => [name, t(key, { n: value.toLocaleString(boot.language, { minimumFractionDigits: 1, maximumFractionDigits: 1 }) })];
const extras = () => {
  const { servers, sites, programs, startup } = S.found;
  return [
    servers.length ? pairs("tech.dns_title", servers.map(([name, good]) => [name, answer(good, good ? "tech.dns_yes" : "tech.dns_no")])) : "",
    sites.length ? pairs("tech.sites", sites.map(([name, state]) => [name, answer(state === "open", `tech.site_${state}`)])) : "",
    programs.memory || programs.processor ? `<div class="tops">${programs.memory ? pairs("tech.top_memory", programs.memory.map(amount("home.gb"))) : ""}${programs.processor ? pairs("tech.top_processor", programs.processor.map(amount("scan.percent"))) : ""}<p class="muted">${t("tech.top_note")}</p></div>` : "",
    startup?.length ? `<section>${details("startup", `<b>${t("root.startup", { n: startup.length })}</b>`, `<ul class="names">${startup.map((name) => `<li>${esc(name)}</li>`).join("")}</ul><p class="muted">${t("tech.startup_note")}</p>`)}</section>` : "",
  ].join("");
};

/* Screens of the next steps of v0.5. The terminal already does their work. */
const soon = (key, text) => ({ main: `${bar(key)}<div class="body"><p class="note">${t("home.soon")}</p>${command(text)}${message()}</div>` });

const TECH_SCREENS = {
  home: () => ({ main: `${bar("home.title", button("scan", "home.menu_scan", { main: true }))}
    <div class="split"><div><table>${heads(["home.symptom", "home.checks", "home.time", "home.level"])}<tbody>${S.home.symptoms.map(symptomRow).join("")}</tbody></table>${message()}</div>
    <aside class="info"><section><h2>${t("home.last")}</h2>${lastReport(S.home.last)}</section>
    <section><h2>${t("home.this_pc")}</h2><div id="pc">${thisPc()}</div>${link("device", "home.open_device")}</section></aside></div>` }),

  scan: () => ({ main: `${bar("home.menu_scan", `<p id="time" role="status">${estimate()}</p>${button("start", "scan.start", { main: true, disabled: !S.picks.size })}`)}
    <div class="find">${icon("E721")}<input type="search" name="find" placeholder="${t("scan.search")}" aria-label="${t("scan.search")}" value="${esc(S.query)}"></div>
    <div class="choices" id="choices">${choices()}</div>` }),

  scanning: () => {
    const p = { ...S.progress, done: S.progress.checks.length };
    const ask = `<section class="ask" role="alertdialog" aria-labelledby="ask" aria-describedby="ask_text"><h2 id="ask">${t("scan.stop_title")}</h2><p id="ask_text">${t("scan.stop_text")}</p>
      <div class="acts">${button("keep", "scan.keep", { main: true })}${button("stop", "scan.stop")}</div></section>`;
    return { main: `${bar(symptomKey(S.symptom), button("cancel", "scanning.cancel", { disabled: S.asking }))}
    <div class="split half">${checkList()}<div class="detail">${S.asking ? ask : ""}<section>${progress(p)}</section>${scanLog()}</div></div>` };
  },

  results: () => ({ main: `${bar(symptomKey(S.result.symptom), `<div class="counts">${counts()}</div>${button("scan", "home.menu_scan", { main: true })}`)}
    <div class="split half">${checkList()}<div class="detail"><section><p>${summary(S.result)}</p>${programError()}${message()}</section>
      ${S.found ? causes() + extras() : `<p class="muted" role="status">${t("root.looking")}</p>`}${scanLog()}</div></div>` }),
  problem: () => ({ main: `<div class="body">${problemView()}</div>` }),

  device: () => soon("home.menu_device", "cruzdiag-tech device"),
  reports: () => soon("home.menu_reports", "cruzdiag-tech scan --save"),

  settings: () => ({ main: `${bar("settings.title")}<div class="body"><div class="group">${language()}</div>
    <div class="group">${radios("theme", "tech.theme", { dark: t("tech.dark"), light: t("tech.light") }, boot.theme)}</div>${about()}${message()}</div>` }),
};

const readPc = guard(async () => {
  S.pc = await api.this_pc();
  if (S.screen === "home") document.getElementById("pc").innerHTML = thisPc();
});
/* The results are shown at once. Asking other DNS servers or opening the own sites takes longer. */
const finished = async () => {
  S.progress = await api.progress();
  const result = S.result;
  S.found = null;
  S.open = new Set();
  go("results");
  const found = await api.explain();
  if (S.result !== result) return; // Another scan has ended in the meantime.
  S.found = found;
  if (S.screen === "results") draw(false);
};
const show = (screen) => () => go(screen);
const newScan = (name) => { S.query = ""; choose(name); go("scan"); };

const TECH_ACTIONS = {
  scan: () => newScan(""),
  device: show("device"),
  reports: show("reports"),
  settings: show("settings"),
  pick: (target) => newScan(target.value),
  clear: () => { S.query = root.querySelector("[name=find]").value = ""; refresh(); root.querySelector("[name=find]").focus(); },
  start: async () => { S.asking = false; await follow(await api.start_checks(S.symptom, [...S.picks])); },
  cancel: () => { S.asking = true; draw(false); focusOn("keep"); },
  keep: () => { S.asking = false; draw(false); focusOn("cancel"); },
  stop: async () => { clearTimeout(timer); S.result = await api.cancel_scan(); await edition.finished(); },
  back: () => go(S.back),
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

const TECH_CHANGES = {
  symptom: (field) => { choose(field.value); refresh(); },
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
document.addEventListener("keydown", (event) => { if (event.key === "Escape" && running() && S.asking) TECH_ACTIONS.keep(); });

/* The menu waits while there is a scan, so none is left running out of sight. */
const inScan = () => ["scan", "scanning", "results", "problem"].includes(S.screen);

/* The first run and the failure notice look like the client's: nothing else to do there. */
const dense = (view) => `<div class="console"><div class="side">${brand()}<nav aria-label="${t("home.menu")}">${MENU.map(([name, code]) =>
  `<button data-do="${name}"${S.screen === name || (name === "scan" && inScan()) ? ' aria-current="page"' : ""}${running() ? " disabled" : ""}>${icon(code)}${t(`home.menu_${name}`)}</button>`).join("")}</nav>
  <footer>${t("home.level")}: ${t("home.basic")}<br>${esc(boot.languages[boot.language])}, v${esc(boot.version)}</footer></div><main>${view.main}</main></div>`;

launch({
  home: async () => { S.home = await api.home(); go("home"); if (!S.pc) readPc(); },
  frame: (view) => (S.screen === "first" || S.screen === "failure" ? `<div class="wide">${wide(view)}</div>` : dense(view)),
  drawn: () => root.querySelector("table .now")?.scrollIntoView({ block: "nearest" }),
  finished,
  screens: TECH_SCREENS,
  actions: TECH_ACTIONS,
  changes: TECH_CHANGES,
});
