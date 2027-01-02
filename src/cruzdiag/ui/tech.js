"use strict";
/* Window of the technician edition: a menu, a search that is always in view, and tabs with short
   lists. The client edition does not include it. */

const MENU = [["home", "E80F"], ["diagnosis", "E9D9"], ["clean", "EA99"], ["fixes", "E90F"], ["device", "E977"], ["reports", "E8A5"], ["settings", "E713"]];
const MENU_ICON = Object.fromEntries(MENU);
const CATEGORY_ICON = { disk: "EDA2", perf: "EC4A", net: "E701", win: "E770", sec: "EA18", dev: "E772", fail: "EBE8" };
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
const heading = (html) => `<h1 tabindex="-1">${html}</h1>`;
const bar = (key, action = "") => `<div class="top">${title(key)}${action}</div>`;
const line = (name, value) => `<dt>${name}</dt><dd>${value}</dd>`;
/* The button itself says that it was copied, so the page does not move. */
const command = (text) => `<div class="box"><code>${esc(text)}</code><button class="btn" data-do="copyCommand" aria-live="polite">${icon("E8C8")}<span>${t("failure.copy")}</span></button></div>`;
const badge = (status, text) => `<span class="badge ${status}">${icon(ICON[status])}${text}</span>`;

const heads = (keys) => `<thead><tr>${keys.map((key) => `<th scope="col">${t(key)}</th>`).join("")}</tr></thead>`;

const st = (status, text) => `<span class="st ${status}">${icon(ICON[status])}${text}</span>`;

/* One line of a list. It opens something, or shows it beside the list. */
const row = (action, value, { code, name, note = "", end = "", now = false }) =>
  `<button class="row" data-do="${action}" value="${esc(value)}"${now ? ' aria-current="true"' : ""}>${code ? icon(code) : ""}<span><b>${name}</b>${note ? `<span class="muted">${note}</span>` : ""}</span>${end}</button>`;
/* ``n`` is a figure beside the name of the tab, with the color of its status. */
const tabs = (action, key, list, chosen) => `<div class="tabs" role="tablist" aria-label="${t(key)}">${list.map(({ id, text, n, status = "" }) =>
  `<button role="tab" data-do="${action}" value="${id}" aria-selected="${id === chosen}" tabindex="${id === chosen ? 0 : -1}">${text}${n ? `<b class="st ${status}">${n}</b>` : ""}</button>`).join("")}</div>`;
/* A short list, and beside it what was chosen. */
const two = (rows, chosen, name) => `<div class="two"><div class="list" data-keep="${esc(name)}">${rows}</div><div class="detail" data-keep="${esc(`${name} ${chosen.id}`)}">${chosen.html}</div></div>`;

/* A long time in seconds says nothing. */
const plainDuration = (n) => (n < 120 ? plain("home.seconds", { n }) : plain("home.minutes", { n: Math.round(n / 60) }));
const duration = (n) => esc(plainDuration(n));
const symptomRow = ({ name, steps, seconds }) => row("pick", name, {
  name: t(symptomKey(name)), note: t(`home.${name}`), end: `<span class="muted num">${t("home.checks_time", { n: steps.length, time: plainDuration(seconds) })}</span>` });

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

/* The checks by hand: one tab for each category. */
const ofCategory = (id) => S.home.modules.filter((m) => m.category === id);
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
  const picked = (id) => ofCategory(id).filter((m) => S.picks.has(m.name)).length;
  const list = S.scanTab === "symptoms"
    ? `<table>${heads(["home.symptom", "home.time"])}<tbody>${S.home.symptoms.map(symptomChoice).join("")}</tbody></table>`
    : `<table>${heads(["report.check", "home.level", "mode.title", "scan.cost"])}<tbody>${ofCategory(S.scanTab).map(moduleChoice).join("")}</tbody></table>${S.scanTab === "net" ? `<p class="muted after">${t("scan.order")}</p>` : ""}`;
  return `${tabs("scanTab", "results.tabs", [{ id: "symptoms", text: t("scan.symptoms") }, ...S.home.categories.map((id) => ({ id, text: t(`category.${id}`), n: picked(id) }))], S.scanTab)}
    <div class="list" data-keep="scan ${S.scanTab}">${list}</div>`;
};
/* Only what depends on the choice, so the list keeps its place. */
const refresh = () => {
  const active = mark(document.activeElement);
  document.getElementById("time").innerHTML = estimate();
  root.querySelector("[data-do=start]").disabled = !S.picks.size;
  document.getElementById("choices").innerHTML = choices();
  if (document.activeElement === document.body) focusOn(active);
};

/* Scanning and results. */
const running = () => S.screen === "scanning";
const part = () => (S.progress.part ? t("scan.percent", { n: S.progress.part }) : "");
const BAD = ["critical", "warning"];
const checkOf = (name) => S.progress.checks.find((check) => check.name === name);
const statusOf = (name) => checkOf(name)?.status || "not_tested";
/* A check that this version does not know is never left out. */
const categoryOf = (name) => module(name)?.category || "fail";
const inCategory = (id) => S.progress.steps.filter((name) => categoryOf(name) === id);
const scanned = () => S.home.categories.filter((id) => inCategory(id).length);
const badOf = (names) => names.filter((name) => BAD.includes(statusOf(name)));
const ORDER_OF = ["critical", "warning", "ok", "skipped"];
const worst = (names) => ORDER_OF.find((status) => names.some((name) => statusOf(name) === status)) || "not_tested";

/* Only OK when everything was checked. */
const categoryState = (names) => {
  const status = worst(names), left = names.filter((name) => ["skipped", "not_tested"].includes(statusOf(name))).length;
  return status === "ok" && left ? st("skipped", t("done.skipped", { n: left })) : st(status, t(`status.${status}`));
};

/* While it scans: each category with how far it is, not one long list. */
const scanRow = (id) => {
  const names = inCategory(id), done = names.filter(checkOf), now = names.includes(S.progress.steps[S.progress.checks.length]);
  const state = done.length === names.length ? categoryState(names) : now ? `<span class="badge testing">${t("scan.testing")}</span>`
    : done.length ? "" : `<span class="muted">${t("scan.waiting")}</span>`;
  return `<div class="row${now ? " now" : ""}"${now ? ' aria-current="step"' : ""}>${icon(CATEGORY_ICON[id])}<span><b>${t(`category.${id}`)}</b><span class="muted">${t("scan.of", { n: done.length, total: names.length })}</span></span>${state}</div>`;
};
const testing = () => {
  const name = S.progress.steps[S.progress.checks.length];
  return name ? `<p role="status"><b>${t(`check.${name}`)}</b><br><span class="muted">${t(`doing.${name}`)} <span id="part">${part()}</span></span></p>` : "";
};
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
const solveButton = (key) => `<button class="btn main" data-do="solve" value="${key}">${t(key === "startup" ? "solve.startup_button" : key === "windows_disk" ? "solve.clean_button" : "solve.button")}</button>`;
const solution = (key) => (S.fixes?.[key] === undefined ? "" : S.fixes[key] === "solved" ? `<div class="acts">${outcome("solved")}</div>`
  : `<div class="acts">${solveButton(key)}${S.fixes[key] ? outcome(S.fixes[key]) : ""}</div>`);

/* The causes. The first is open, and each of the others opens with a click. */
const seen = ({ check, data, values }) => `<li>${t(`check.${check}`)}: ${t(data, values)}</li>`;
const causeSteps = (cause) => `<p class="sure"><b>${t(`confidence.${cause.confidence}`)}</b></p><h3>${t("root.evidence")}</h3><ul class="seen">${cause.evidence.map(seen).join("")}</ul>
  ${cause.related ? `<p class="hint">${t("root.related", { title: plain(`${cause.related}.title`) })}</p>` : ""}${cause.unsure ? `<p class="hint">${t("root.unsure")}</p>` : ""}${solution(cause.key)}<h3>${t("root.why")}</h3><p>${t(`${cause.key}.why`)}</p>
  <h3>${t("root.fix")}</h3><ol class="steps">${plain(`${cause.key}.steps`).trim().split("\n").map((step) => `<li>${esc(step)}</li>`).join("")}</ol>
  <p>${t(`${cause.key}.command`)}</p>${command(cause.command)}`;
const details = (name, heading, body) => `<details data-name="${name}"${S.open.has(name) ? " open" : ""}><summary>${heading}</summary><div>${body}</div></details>`;
/* What all of it means, which goes before the main problem. */
const overall = () => {
  const { causes: found, clean, unsettled, mechanical, conclusion } = S.found;
  const advice = clean ? `root.none_${S.result.symptom}` : S.result.to_review && !S.result.complete && !found.length ? "root.stopped_early" : "";
  return `${conclusion.length ? `<section class="verdict"><h2>${t("root.conclusion")}</h2>${conclusion.map((key) => `<p>${t(`verdict.${key}`)}</p>`).join("")}</section>` : ""}${unsettled ? `<p class="hint">${t("root.unsettled")}</p>` : ""}${advice ? `<p>${t(advice)}</p>` : ""}${mechanical ? `<p class="hint">${t("root.mechanical")}</p>` : ""}`;
};
/* Advice that is not about a problem. */
const care = () => `<section><h2>${t("root.care")}</h2><p class="muted">${t("root.care_note")}</p><ul class="seen">${S.found.care.map(([key, values]) => `<li>${t(`care.${key}`, values)}</li>`).join("")}</ul></section>`;

/* What goes in "Important": the causes, what no cause explains, and what goes with the whole scan. */
const causeId = (key) => `cause:${key}`;
const checkItem = (name) => {
  const check = checkOf(name), consequence = S.found?.causes.some((c) => c.consequences.includes(name));
  return { id: `check:${name}`, name: t(`check.${name}`), status: statusOf(name),
    note: check ? t(`data.${check.data}`, check.values) + (consequence ? `, ${t("root.consequence")}` : "") : t("scan.not_reached") };
};
const causeItem = (c, n) => ({ id: causeId(c.key), name: t(`${c.key}.title`), status: c.status, note: n ? t(`check.${c.check}`) : t(c.layer ? "root.title" : "root.main") });
const important = () => {
  const found = S.found?.causes || [];
  const known = new Set(found.flatMap((c) => [c.check, ...c.consequences, ...c.evidence.map((e) => e.check)]));
  const more = S.progress.steps.filter((name) => (BAD.includes(statusOf(name)) && !known.has(name)) || (name === "startup" && S.fixes?.startup !== undefined));
  const order = (item) => ORDER_OF.indexOf(item.status);
  return [...found.map(causeItem), ...more.map(checkItem).sort((a, b) => order(a) - order(b))];
};
const items = () => (S.tab !== "important" ? inCategory(S.tab).map(checkItem) : [...important(),
  ...(S.found && !S.found.causes.length ? [{ id: "summary", name: t("results.summary"), note: "" }] : []),
  ...(S.found?.care.length ? [{ id: "care", name: t("root.care"), note: "" }] : []),
  ...(S.progress.events.length ? [{ id: "log", name: t("scan.log"), note: "" }] : [])]);
/* What was chosen, or else the first one that matters. */
const chosenItem = (list) => (list.find(({ id }) => id === S.item) || list.find(({ status }) => BAD.includes(status)) || list[0])?.id || "";

const extrasOf = (names) => { const all = extras(); return [...new Set(names)].map((name) => all[name] || "").join(""); };
const causeDetail = (cause) => {
  const first = cause === S.found.causes[0];
  return `${first ? overall() : ""}<section>${badge(cause.status, t(first ? (cause.layer ? "root.title" : "root.main") : `status.${cause.status}`))}<h2>${t(`${cause.key}.title`)}</h2>${causeSteps(cause)}</section>${extrasOf([cause.check, ...cause.evidence.map((e) => e.check)])}`;
};
const checkDetail = (name) => {
  const { status, note } = checkItem(name), found = S.found?.causes || [];
  const own = found.find((c) => c.check === name), from = own ? null : found.find((c) => c.consequences.includes(name) || c.evidence.some((e) => e.check === name));
  const needsAdminNow = checkOf(name)?.data === "needs_admin" && !S.home.admin && !S.result.received;
  return `<section>${badge(status, t(`status.${status}`))}<h2>${t(`check.${name}`)}</h2><p>${note}</p></section>
    ${own ? `<section><h2>${t(`${own.key}.title`)}</h2>${causeSteps(own)}</section>` : ""}
    ${from ? `<section><p>${t("results.part_of")}</p><button class="link" data-do="openItem" value="${causeId(from.key)}">${t(`${from.key}.title`)}</button></section>` : ""}
    ${needsAdminNow ? `<section><p>${t("solve.needs_admin")}</p><div class="acts">${button("restartAsAdmin", "scan.restart_admin")}</div></section>` : ""}
    ${status === "ok" && !own && !from && S.fixes?.[name] === undefined ? `<p class="muted">${t("results.fine")}</p>` : ""}${S.found ? extrasOf([name]) : ""}`;
};
const itemDetail = (id) => {
  const [kind, name] = id.split(":");
  if (S.tab === "important" && !S.found) return `<p class="muted" role="status">${t("root.looking")}</p>`;
  if (kind === "cause") return causeDetail(S.found.causes.find((c) => c.key === name));
  if (kind === "check") return checkDetail(name);
  return { summary: () => overall() || `<p>${summary(S.result)}</p>`, care, log: scanLog }[kind]?.() || "";
};
const resultTabs = () => {
  const list = important(), first = list.find(({ status }) => status === "critical") || list[0];
  return tabs("tab", "results.tabs", [{ id: "important", text: t("results.important"), n: list.length, status: first?.status },
    ...scanned().map((id) => { const bad = badOf(inCategory(id)); return { id, text: t(`category.${id}`), n: bad.length, status: bad.length ? worst(bad) : "" }; })], S.tab);
};

/* What goes with each check. The names of servers, sites, drivers and running or startup programs never reach the report. */
const pairs = (key, rows, note = "") => `<section><h2>${t(key)}</h2>${rows.length ? `<dl class="pairs">${rows.map(([name, html]) => line(esc(name), html)).join("")}</dl>` : `<p class="muted">${t("tech.top_none")}</p>`}${note}</section>`;
const answer = (good, key) => `<span class="st ${good ? "ok" : "warning"}">${icon(ICON[good ? "ok" : "warning"])}${t(key)}</span>`;
const amount = (key) => ([name, value]) => [name, t(key, { n: value.toLocaleString(boot.language, { minimumFractionDigits: 1, maximumFractionDigits: 1 }) })];
const extras = () => {
  const { servers, sites, programs, closings, services, devices, events, reports, updates, drivers, cards, bios, installed, recent, space, startup } = S.found;
  return {
    dns: servers.length ? pairs("tech.dns_title", servers.map(([name, good]) => [name, answer(good, good ? "tech.dns_yes" : "tech.dns_no")])) : "",
    web: sites.length ? pairs("tech.sites", sites.map(([name, state]) => [name, answer(state === "open", `tech.site_${state}`)])) : "",
    space: space.length ? pairs("details.space", space.map((row) => [plain(row.label), t(row.data, row.values)]), `<p class="muted">${t("tech.space_note")}</p>`) : "",
    installed: installed.length ? pairs("tech.installed", installed.map(([name, group]) => [name, t(`tech.group_${group}`)]), `<p class="muted">${t("tech.installed_note")}</p>`) : "",
    recent: recent.length ? pairs("tech.recent", recent.map(([name, n]) => [name, t("tech.days_ago", { n })]), `<p class="muted">${t("tech.recent_note")}</p>`) : "",
    closings: closings.length ? pairs("tech.closings", closings.map(([name, n]) => [name, esc(n)]), `<p class="muted">${t("tech.closings_note")}</p>`) : "",
    services: services.length ? pairs("tech.services", services.map(([name, state]) => [name, t(`tech.service_${state}`)])) : "",
    devices: devices.length ? pairs("tech.devices", devices.map(([name, n, model]) => [name || plain("tech.device_unknown"), [t("tech.device_code", { n }), esc(model)].filter(Boolean).join(" · ")]), `<p class="muted">${t("tech.devices_note")}</p>`) : "",
    events: events.length ? pairs("tech.events", events.map(([name, n]) => [name, esc(n)]), `<p class="muted">${t("tech.events_note")}</p>`) : "",
    kernel_reports: reports.length ? pairs("tech.reports", reports.map(([name, n]) => [name, esc(n)]), `<p class="muted">${t("tech.reports_note")}</p>`) : "",
    update_failures: updates.length ? pairs("tech.updates", updates.map(([name, n]) => [name, esc(n)]), `<p class="muted">${t("tech.updates_note")}</p>`) : "",
    drivers: drivers.length ? pairs("tech.drivers", drivers.map(([name, state]) => [name || plain("tech.device_unknown"), t(`tech.driver_${state}`)]), `<p class="muted">${t("tech.drivers_note")}</p>`) : "",
    graphics: cards.length ? pairs("tech.cards", cards.map(([name, version]) => [name || plain("check.graphics"), esc(version)])) : "",
    bios: bios.length ? pairs("tech.bios", bios.map(([maker, version]) => [maker || plain("check.bios"), esc(version)]), `<p class="muted">${t("tech.bios_note")}</p>`) : "",
    memory: programs.memory ? pairs("tech.top_memory", programs.memory.map(amount("home.gb")), `<p class="muted">${t("tech.top_note")}</p>`) : "",
    processor: programs.processor ? pairs("tech.top_processor", programs.processor.map(amount("scan.percent")), `<p class="muted">${t("tech.top_note")}</p>`) : "",
    startup: startup?.length ? `<section>${details("startup", `<b>${t("root.startup", { n: startup.length })}</b>`, `<ul class="names">${startup.map((name) => `<li>${esc(name)}</li>`).join("")}</ul><p class="muted">${t("tech.startup_note")}</p>`)}${S.fixes?.startup === undefined ? "" : `<p class="hint">${t("solve.startup_note")}</p>${solution("startup")}`}</section>` : "",
  };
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
/* What can be cleaned. Each block is as big as what it takes, and the list beside it says what each
   one is. An open browser is only closed if it is chosen. */
const TABS = ["temporary", "browsers", "graphics", "windows", "leftovers"];
const shownPlaces = () => S.solve.programs.filter((p) => S.solve.tab === "all" || p.tab === S.solve.tab).sort((a, b) => b.mb - a.mb);
const amountOf = (mb) => (mb < 1024 ? plain("value.size_mb", { n: mb }) : plain("value.size_gb", { n: Math.floor(Math.round((mb * 10) / 1024) / 10), tenth: Math.round((mb * 10) / 1024) % 10 }));
const placeRow = ({ id, size, admin, open, group }) => `<label class="row"><input type="checkbox" name="program" value="${esc(id)}"${S.solve.chosen.has(id) ? " checked" : ""}><span><b>${t(`place.${id}`)}</b><span class="muted">${t(id.startsWith("browser_") ? "place_note.browser" : `place_note.${id}`)}${
  open ? ` ${t("solve.closes", { name: plain("value.these", { text: open }) })}` : ""}${admin && !S.solve.is_admin ? ` ${t("solve.admin_only")}` : ""}</span></span><span class="num${group === "lose" ? " st warning" : ""}">${state(size)}</span></label>`;
const cleanFoot = () => {
  const { programs, chosen, from } = S.solve, picked = programs.filter((p) => chosen.has(p.id));
  return `<div class="foot"><p role="status"><b>${picked.length ? t("clean.chosen", { size: amountOf(picked.reduce((sum, p) => sum + p.mb, 0)), n: picked.length }) : t("clean.nothing")}</b><br><span class="muted">${t(picked.length ? "solve.undo_never" : "clean.nothing_note")}</span></p>
    ${from === "home" ? "" : button("leaveSolve", "solve.cancel")}${picked.length ? button("dropAll", "clean.drop") : ""}${button("lookPrograms", "solve.next", { main: true, disabled: !picked.length })}</div>`;
};
const cleanScreen = () => {
  const { programs, tab, chosen } = S.solve, here = TABS.filter((id) => programs.some((p) => p.tab === id));
  const picked = (id) => programs.filter((p) => p.tab === id && chosen.has(p.id)).length;
  const groups = ["free", "lose"].filter((group) => shownPlaces().some((p) => p.group === group));
  return `<div class="top">${title("fix.windows_disk")}</div><p class="lead-line">${t("solve.choose_places_text")}</p>
    ${tabs("cleanTab", "results.tabs", [{ id: "all", text: t("clean.all") }, ...here.map((id) => ({ id, text: t(`clean.${id}`), n: picked(id) }))], tab)}
    <div class="two even"><div class="blocks"><div class="tree" id="tree" aria-hidden="true"></div><p class="legend">${groups.map((group) => `<span class="${group}">${t(`solve.group_${group}`)}</span>`).join("")}</p></div>
    <div class="list" data-keep="clean ${tab}">${shownPlaces().map(placeRow).join("")}</div></div>${message()}${cleanFoot()}`;
};
/* Rectangles as big as their value and as square as possible: each row takes the short side, and
   grows while that makes its blocks more square. */
const squares = (list, x, y, width, height) => {
  if (!list.length) return [];
  const scale = (width * height) / list.reduce((sum, item) => sum + item.weight, 0), side = Math.min(width, height);
  const depth = (items) => (items.reduce((sum, item) => sum + item.weight, 0) * scale) / side;
  const longest = (items) => Math.max(...items.map((item) => { const length = (item.weight * scale) / depth(items); return Math.max(length / depth(items), depth(items) / length); }));
  let n = 1;
  while (n < list.length && longest(list.slice(0, n + 1)) <= longest(list.slice(0, n))) n += 1;
  const taken = list.slice(0, n), deep = depth(taken), across = width < height;
  let at = 0;
  const placed = taken.map((item) => {
    const length = (item.weight * scale) / deep, from = at;
    at += length;
    return { ...item, ...(across ? { x: x + from, y, width: length, height: deep } : { x, y: y + from, width: deep, height: length }) };
  });
  return [...placed, ...(across ? squares(list.slice(n), x, y + deep, width, height - deep) : squares(list.slice(n), x + deep, y, width - deep, height))];
};
const drawTree = () => {
  const tree = document.getElementById("tree");
  if (!tree) return;
  const shown = shownPlaces(), least = shown.reduce((sum, p) => sum + p.mb, 0) / 25; // The smallest can still be pressed.
  const blocks = squares(shown.map((p) => ({ ...p, weight: Math.max(p.mb, least, 1) })), 0, 0, tree.clientWidth, tree.clientHeight);
  tree.innerHTML = blocks.map(({ id, group, size, x, y, width, height }) => {
    const on = S.solve.chosen.has(id), tight = height < 56;
    const text = `<span>${width > 84 && height > 26 ? `<b>${t(`place.${id}`)}</b>` : ""}${tight ? "" : state(size)}</span>${on ? icon(ICON.check) : ""}`;
    return `<button class="${group}${on ? " on" : ""}${tight ? " tight" : ""}" data-do="block" value="${esc(id)}" tabindex="-1" title="${t(`place.${id}`)}: ${state(size)}" style="left:${x}px;top:${y}px;width:${width}px;height:${height}px">${text}</button>`;
  }).join("");
};
const chooseView = ({ fix, programs, chosen, is_admin: isAdmin }) => (!programs.length ? `<p>${t(fix === "windows_disk" ? "solve.nothing_to_clean" : "solve.no_programs")}</p><div class="acts">${leave()}</div>`
  : `<h2>${t("solve.choose")}</h2><p>${t("solve.choose_text")}</p><ul class="programs">${programs.map(({ id, name, admin }) =>
    `<li><label class="pick"><input type="checkbox" name="program" value="${esc(id)}"${chosen.has(id) ? " checked" : ""}><span>${esc(name)}${admin && !isAdmin ? ` <span class="muted">${t("solve.admin_only")}</span>` : ""}</span></label></li>`).join("")}</ul>
    <div class="acts">${button("lookPrograms", "solve.next", { main: true, disabled: !chosen.size })}${button("leaveSolve", "solve.cancel")}</div>`);
const planView = ({ plan, phase }) => `<h2>${t("solve.preview")}</h2>${changeTable(plan.changes)}
    ${plan.one_by_one ? `<p>${t("solve.one_by_one")}</p>` : ""}${plan.undo ? "" : `<p>${t(plan.lost ? "solve.undo_never" : plan.undoable ? "solve.undo_yes" : "solve.undo_not_needed")}</p>`}
    ${plan.disk_unknown ? `<p class="hint">${t("solve.disk_unknown")}${plan.is_admin ? "" : ` ${t("solve.disk_unknown_admin")}`}</p>` : ""}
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
    <div class="acts">${leave()}${["results", "fixes"].includes(S.solve.from) && result !== "practice" ? button("scan", "solve.scan_again") : ""}${undo ? `<button class="btn" data-do="undoSolution" value="${esc(undo)}">${t("solve.undo")}</button>` : ""}</div>`;
};
const solveView = () => ({ looking: () => `<p class="wait muted" role="status">${t("solve.looking")}</p>`, choose: chooseView, done: doneView }[S.solve.phase] || planView)(S.solve);
/* Python looks at how the PC is now, which may take some seconds. */
/* ``choice`` is what was chosen before, to go back to it. */
const openSolve = async (from, fix, prepare, choice = null) => {
  const mine = S.solve = { from, fix, choice, phase: "looking", step: 0 };
  go("solve");
  const plan = await prepare();
  if (S.solve !== mine || S.screen !== "solve") return;
  if (!plan.ok) Object.assign(mine, { phase: "done", answer: plan });
  else if (plan.programs) Object.assign(mine, { phase: "choose", programs: plan.programs, is_admin: plan.is_admin, chosen: new Set(), tab: "all" });
  else Object.assign(mine, { phase: "preview", plan });
  draw(false);
  if (S.wanted) showPlace(S.wanted);
};
const choosingPlaces = () => S.screen === "solve" && S.solve.fix === "windows_disk" && S.solve.phase === "choose" && S.solve.programs.length > 0;
/* From the search: its tab and its line, but it is never chosen for anyone. */
const showPlace = (id) => {
  S.wanted = null;
  const place = choosingPlaces() && S.solve.programs.find((p) => p.id === id);
  if (!place) return;
  S.solve.tab = place.tab;
  draw(false);
  focusOn(`program=${id}`);
};
/* What a solution changed. The one that was left half done has its own notice on Home. */
const undoButton = ({ id, undoable }) => (undoable ? `<button class="btn" data-do="undoSolution" value="${esc(id)}">${t("solve.undo")}</button>` : "");
const operation = (o) => `<section class="operation"><div class="head"><div><h2>${t(`fix.${o.fix}`)}</h2><p class="muted">${esc(o.date)}${o.undo_date ? ` · ${t("solve.undone_on", { date: o.undo_date })}` : ""}</p></div>${outcome(o.outcome)}${undoButton(o)}</div>
  ${changeTable(o.changes, true, o.made)}${o.recovered ? `<p>${t("solve.recovered")}: ${state(o.recovered)}</p>` : ""}${o.replaced ? `<p class="muted">${t("solve.undo_newer")}</p>` : ""}</section>`;
const unfinished = () => S.home.unfinished.map((o) => `<section class="admin unfinished"><div><b>${t("solve.unfinished_title")}: ${t(`fix.${o.fix}`)}</b><p>${esc(o.date)}. ${t(o.undoable ? "solve.unfinished_text" : "solve.unfinished_final")}</p></div>
  ${o.undoable ? `<button class="btn" data-do="undoSolution" value="${esc(o.id)}">${t("solve.back")}</button>` : ""}<button class="btn" data-do="keepUnfinished" value="${esc(o.attempt)}">${t("solve.keep")}</button></section>`).join("");
const solutionsSwitch = () => `<section class="group">${radios("solutions", "solve.switch", Object.fromEntries(["on", "practice", "off"].map((name) => [name, t(`solve.switch_${name}`)])), S.options.solutions)}
  <p class="muted">${t("solve.switch_note")}</p></section>`;
/* The solutions: what this scan can solve, what CruzDiag knows how to solve, and the history. */
const fixTabs = (chosen) => tabs("fixTab", "results.tabs", [{ id: "fixes", text: t("fixes.now"), n: Object.values(S.result && S.fixes ? S.fixes : {}).filter((ended) => ended !== "solved").length }, { id: "history", text: t("solve.history") }], chosen);
const turnedOff = () => `<div class="body"><p>${t("fixes.off")}</p><div class="acts">${button("openSwitch", "fixes.open_settings")}</div>${message()}</div>`;
const fixesView = () => {
  if (!S.home.can_solve) return turnedOff();
  const now = Object.keys(S.result && S.fixes ? S.fixes : {});
  return `<div class="body fixes">${message()}<section><h2>${t("fixes.in_scan")}</h2>${now.length ? now.map((key) => `<div class="row"><span><b>${t(`fix.${key}`)}</b><span class="muted">${key === "startup" ? t("solve.startup_note") : t(`${key}.title`)}</span></span>${solution(key)}</div>`).join("")
    : `<p class="muted">${t(!S.result ? "fixes.no_scan" : S.result.received ? "fixes.received" : "fixes.none")}</p>`}</section>
    <section><h2>${t("fixes.known")}</h2><p class="muted">${t("fixes.known_note")}</p><ul class="seen">${S.home.fixes.map((key) => `<li>${t(`fix.${key}`)}</li>`).join("")}</ul></section></div>`;
};

/* Home. After a scan it says first what matters, and then each category. */
const mainProblem = () => {
  const [first] = S.found?.causes || [];
  if (!S.found) return `<p class="muted" role="status">${t("root.looking")}</p>`;
  if (!first) return "";
  return `<section class="problem ${first.status}"><h2>${t(`${first.key}.title`)}</h2><p>${t(`${first.key}.why`)}</p>
    <div class="acts">${!S.home.can_solve || [undefined, "solved"].includes(S.fixes?.[first.key]) ? "" : solveButton(first.key)}<button class="btn" data-do="openItem" value="${causeId(first.key)}">${t("home.see_problem")}</button></div></section>`;
};
const categoryRow = (id) => {
  const names = inCategory(id), bad = badOf(names);
  return row("openCategory", id, { code: CATEGORY_ICON[id], name: t(`category.${id}`), note: t("home.checks_n", { n: names.length }),
    end: bad.length ? st(worst(bad), t("home.to_review", { n: bad.length })) : categoryState(names) });
};
const foundTitle = () => {
  const { received, complete, to_review: n } = S.result;
  return received ? t("home.other_pc") : !complete ? t("incomplete.title") : n === 0 ? t("home.found_none") : n === 1 ? t("home.found_one") : t("home.found_many", { n });
};
const homeList = () => (S.result
  ? `${heading(foundTitle())}<p class="muted">${t(symptomKey(S.result.symptom))}${S.result.skipped ? `. ${t("done.skipped", { n: S.result.skipped })}` : ""}</p>${mainProblem()}<div class="rows">${scanned().map(categoryRow).join("")}</div>`
  : `${title("home.title")}<div class="rows">${S.home.symptoms.map(symptomRow).join("")}</div>`);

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
const WRONG = { disk_percent: "options.bad_free", disk_gb: "options.bad_free_gb", memory: "options.bad_used", processor: "options.bad_used", server: "options.bad_server", site: "options.bad_site" };
const badText = (key) => (S.wrong.has(key) ? plain(WRONG[key.split(".")[0]]) : "");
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

const OPTION_TABS = ["general", "tests", "solutions", "files"];
const OPTIONS = {
  general: () => `<div class="columns"><div><div class="group">${language()}</div><div class="group">${radios("theme", "tech.theme", { dark: t("tech.dark"), light: t("tech.light") }, boot.theme)}</div></div><div>${newer()}${about()}</div></div>`,
  tests: () => `<div class="columns"><div><section class="group"><table class="limits">${heads(["options.limits", "status.warning", "status.critical"])}<tbody>${Object.entries(S.typed.limits).map(limitRow).join("")}</tbody></table></section>${list("server", "tech.dns_servers", "options.servers_note", S.typed.server)}</div>
    <div>${list("site", "tech.test_sites", "options.sites_note", S.typed.site)}${resetTests()}</div></div>`,
  solutions: solutionsSwitch,
  files: () => `<section class="group"><h2>${t("tech.reports_folder")}</h2><div class="box"><code>${esc(S.options.folder)}</code></div><div class="acts">${button("chooseFolder", "options.change")}${S.options.default_folder ? "" : button("resetFolder", "options.reset_folder")}</div></section>${move()}`,
};

/* The search of every screen. It finds checks, symptoms, what can be cleaned, solutions, settings
   and screens, by their name or by the words that people use (the "words" of the catalog). */
const simple = (text) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
const wordsOf = (id) => boot.texts[boot.language][`words.${id}`] || "";
const FOUND_OPTIONS = [["language", "general", "settings.language"], ["theme", "general", "tech.theme"], ["new_versions", "general", "options.updates"], ["limits", "tests", "options.limits"], ["servers", "tests", "tech.dns_servers"],
  ["sites", "tests", "tech.test_sites"], ["switch", "solutions", "fixes.switch"], ["folder", "files", "tech.reports_folder"], ["move", "files", "options.move"]];
const FOUND_SCREENS = [["history", "fixes", "solve.history"], ["device", "device", "device.title"], ["openReport", "reports", "reports.open_client"], ["reports", "reports", "reports.pc"]];
const searchable = () => {
  const status = (name) => (S.result && S.progress?.steps.includes(name) ? st(statusOf(name), t(`status.${statusOf(name)}`)) : "");
  return [
    ...S.home.symptoms.map(({ name }) => ({ go: `symptom:${name}`, name: plain(symptomKey(name)), kind: "home.menu_scan", code: "E768", more: `${plain(`home.${name}`)} ${wordsOf(name)}` })),
    ...S.home.modules.map(({ name, category }) => ({ go: `check:${name}`, name: plain(`check.${name}`), kind: `category.${category}`, code: CATEGORY_ICON[category], more: wordsOf(name), end: status(name) })),
    ...S.home.places.map(({ id, tab }) => ({ go: `place:${id}`, name: plain(`place.${id}`), kind: "home.menu_clean", code: MENU_ICON.clean, more: `${plain(`clean.${tab}`)} ${wordsOf(id)}` })),
    ...S.home.fixes.map((key) => ({ go: `fix:${key}`, name: plain(`fix.${key}`), kind: "home.menu_fixes", code: MENU_ICON.fixes, more: wordsOf(key) })),
    ...FOUND_OPTIONS.map(([id, tab, key]) => ({ go: `option:${tab}`, name: plain(key), kind: "home.menu_settings", code: MENU_ICON.settings, more: wordsOf(id) })),
    ...FOUND_SCREENS.map(([action, menu, key]) => ({ go: `screen:${action}`, name: plain(key), kind: `home.menu_${menu}`, code: MENU_ICON[menu], more: wordsOf(action) })),
  ];
};
const MOST_HITS = 8;
/* Accents and capital letters do not count, and every word must appear. The name goes first. */
const hitsOf = (query) => {
  const wanted = simple(query).trim();
  const score = ({ name }) => (simple(name).startsWith(wanted) ? 0 : simple(name).includes(wanted) ? 1 : 2);
  return !wanted ? [] : searchable().filter((e) => { const text = simple(`${e.name} ${plain(e.kind)} ${e.more}`); return wanted.split(/\s+/).every((word) => text.includes(word)); })
    .map((e) => [score(e), e]).sort(([a], [b]) => a - b).slice(0, MOST_HITS).map(([, e]) => e);
};
const showHits = (open = true) => {
  const place = document.getElementById("hits");
  if (!place) return;
  place.hidden = !open || !S.query.trim();
  const found = place.hidden ? [] : hitsOf(S.query);
  place.innerHTML = place.hidden ? "" : found.map(({ go: where, name, kind, code, end }) => `<button class="row" data-do="goTo" value="${where}">${icon(code)}<span><b>${esc(name)}</b></span>${end || ""}<span class="muted">${t(kind)}</span></button>`).join("")
    || `<p role="status">${t("search.none", { query: S.query.trim() })}</p>`;
};
const search = () => `<div class="seek"><div class="find">${icon("E721")}<input type="search" name="find" placeholder="${t("search.label")}" aria-label="${t("search.label")}" value="${esc(S.query)}" autocomplete="off" spellcheck="false"${running() || solving() ? " disabled" : ""}><kbd>Ctrl K</kbd><div class="hits" id="hits" hidden></div></div>${
  S.screen === "scan" ? button("start", "scan.start", { main: true, disabled: !S.picks.size }) : button("scan", "home.menu_scan", { main: true, disabled: running() || solving() })}</div>`;

const TECH_SCREENS = {
  home: () => ({ main: `${unfinished()}<div class="home"><div data-keep="home">${homeList()}${message()}</div>
    <aside class="info" data-keep="aside"><section><h2>${t("home.this_pc")}</h2><div id="pc">${thisPc()}</div>${link("device", "home.open_device")}</section>
    <section><h2>${t("home.last")}</h2>${lastReport(S.home.last)}</section>
    <section><h2>${t("home.at_hand")}</h2><ul class="links"><li>${link("openReport", "reports.open_client")}</li><li>${link("history", "home.undo")}</li></ul></section></aside></div>` }),

  scan: () => ({ main: `${bar("home.menu_scan", `<p id="time" role="status">${estimate()}</p>`)}<div class="tools">${levels()}</div>
    ${deepNote()}${needsAdmin()}${message()}<div class="choices" id="choices">${choices()}</div>` }),

  scanning: () => {
    const p = { ...S.progress, done: S.progress.checks.length };
    const ask = `<section class="ask" role="alertdialog" aria-labelledby="ask" aria-describedby="ask_text"><h2 id="ask">${t("scan.stop_title")}</h2><p id="ask_text">${t("scan.stop_text")}</p>
      <div class="acts">${button("keep", "scan.keep", { main: true })}${button("stop", "scan.stop")}</div></section>`;
    return { main: `${bar(symptomKey(S.symptom), button("cancel", "scanning.cancel", { disabled: S.asking }))}
    <div class="two"><div class="list">${scanned().map(scanRow).join("")}</div><div class="detail" data-keep="scanning">${S.asking ? ask : ""}<section>${progress(p)}</section>${testing()}${scanLog()}</div></div>` };
  },

  results: () => {
    const list = items(), id = chosenItem(list);
    return { main: `<div class="top">${title(symptomKey(S.result.symptom))}<div class="counts">${counts()}</div></div>
    <div class="about">${S.result.received ? `<p class="hint">${t("reports.arrived", { date: S.result.date })}</p>` : ""}${who()}<p>${summary(S.result)} ${link("reports", "reports.view")} ${programError()}</p>${message()}</div>
    ${resultTabs()}${two(list.map((item) => row("item", item.id, { ...item, end: item.status ? st(item.status, t(`status.${item.status}`)) : "", now: item.id === id })).join(""), { id, html: itemDetail(id) }, S.tab)}` };
  },
  problem: () => ({ main: `<div class="body">${problemView()}</div>` }),
  faults: () => ({ main: `<div class="body">${faultsView()}</div>` }),

  solve: () => ({ main: choosingPlaces() ? cleanScreen()
    : `${bar(`fix.${S.solve.fix}`)}<div class="two"><div class="list">${solveSteps()}</div><div class="detail">${solveView()}${message()}</div></div>` }),
  cleanOff: () => ({ main: `${bar("home.menu_clean")}${turnedOff()}` }),
  fixes: () => ({ main: `${bar("home.menu_fixes")}${fixTabs("fixes")}${fixesView()}` }),
  history: () => ({ main: `${bar("home.menu_fixes")}${fixTabs("history")}<div class="body operations" data-keep="history"><p class="muted">${t(S.history.length ? "solve.history_lead" : "solve.history_empty")}</p>${message()}${S.history.map(operation).join("")}</div>` }),

  device: () => ({ main: `${bar("device.title", `${S.sheet ? `<p class="muted">${t("device.taken", { date: S.sheet.date })}</p>` : ""}${button("refresh", "device.refresh", { icon: ICON.retry, disabled: !S.sheet || S.readingAdvanced })}`)}
    <div class="split"><div>${deviceSheet()}</div><aside class="info">${personal()}${message()}</aside></div>` }),

  /* The document opens in its own frame, without permission to run anything. */
  reports: () => ({ main: S.result ? `${bar("home.menu_reports", `${button("results", "reports.results")}${button("openReport", "reports.open_client")}${button("folder", "reports.open_folder")}${button("save", "done.save", { main: true, disabled: !S.preview })}`)}
    <div class="split wider"><div class="paper">${message()}${S.blocked ? button("chooseFolder", "reports.other_folder") : ""}
    ${S.preview ? `<iframe sandbox="" title="${t(`reports.${S.doc.kind}`)}" srcdoc="${esc(S.preview)}"></iframe>` : `<div><p>${t("reports.no_other")}</p><div class="acts">${button("compareWith", "reports.choose_other", { main: true })}</div></div>`}</div>
    <aside class="info">${documentOptions()}</aside></div>`
    : `${bar("home.menu_reports", button("openReport", "reports.open_client"))}<div class="body"><p>${t("reports.none")}</p><p class="muted">${t("reports.none_note")}</p>
    <div class="acts">${button("folder", "reports.open_folder")}</div>${message()}</div>` }),

  settings: () => ({ main: `${bar("settings.title", '<p class="muted" id="kept" role="status"></p>')}${tabs("optionTab", "results.tabs", OPTION_TABS.map((id) => ({ id, text: t(`options.tab_${id}`), n: id === "tests" ? S.wrong.size : 0, status: "critical" })), S.optionTab)}
    <div class="body options" data-keep="settings ${S.optionTab}">${message()}${OPTIONS[S.optionTab]()}</div>` }),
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
  S.found = S.fixes = S.item = null;
  S.tab = "important";
  S.open = new Set();
  newDocument();
  go("results");
  const found = await api.explain();
  const fixes = await api.solutions();
  if (S.result !== result) return; // Another scan has ended in the meantime.
  S.found = found;
  S.fixes = fixes;
  if (["results", "home", "fixes"].includes(S.screen)) draw(false);
};
const show = (screen) => () => go(screen);
const newScan = (name, tab = "symptoms") => { S.scanTab = tab; choose(name); go("scan"); };
const openOptions = async (tab) => {
  if (!S.wrong?.size) await readOptions();
  S.resetting = false;
  S.optionTab = tab;
  go("settings");
};
const openResult = async (tab, item = null) => { S.tab = tab; S.item = item; await TECH_ACTIONS.results(); };
/* Where each result of the search goes. */
const GO = {
  symptom: (name) => newScan(name),
  check: async (name) => {
    if (S.result && S.progress.steps.includes(name)) return openResult(categoryOf(name), `check:${name}`);
    newScan("", categoryOf(name));
    if (usable(module(name))) { toggle(name, true); refresh(); }
    else say(plain("scan.needs_more", { name: plain(`check.${name}`) }));
    focusOn(`module=${name}`);
  },
  place: (id) => TECH_ACTIONS.clean(null, id),
  fix: (key) => (key === "windows_disk" ? TECH_ACTIONS.clean() : TECH_ACTIONS.fixes()),
  option: openOptions,
  screen: (action) => edition.actions[action](),
};

const TECH_ACTIONS = {
  goTo: (target) => { const [kind, name] = target.value.split(":"); S.query = ""; return GO[kind](name); },
  scan: () => newScan(""),
  diagnosis: () => (S.result ? TECH_ACTIONS.results() : newScan("")),
  scanTab: (target) => { S.scanTab = target.value; draw(false); },
  tab: (target) => { S.tab = target.value; S.item = null; draw(false); },
  item: (target) => { S.item = target.value; draw(false); },
  openItem: (target) => openResult("important", target.value),
  openCategory: (target) => openResult(target.value),
  cleanTab: (target) => { S.solve.tab = target.value; draw(false); },
  block: (target) => TECH_CHANGES.program({ value: target.value, checked: !S.solve.chosen.has(target.value) }),
  dropAll: () => { S.solve.chosen.clear(); draw(false); },
  fixTab: (target) => TECH_ACTIONS[target.value](),
  fixes: async () => { S.home = await api.home(); if (S.found) S.fixes = await api.solutions(); go("fixes"); },
  optionTab: (target) => { S.optionTab = target.value; draw(false); },
  openSwitch: () => openOptions("solutions"),
  results: async () => { if (S.found) S.fixes = await api.solutions(); go("results"); },
  solve: (target) => { const key = target.value; return openSolve(S.screen === "fixes" ? "fixes" : "results", key, () => api.prepare_solution(key)); },
  clean: async (target, wanted = null) => {
    S.wanted = wanted;
    S.home = await api.home();
    if (!S.home.can_solve) return go("cleanOff");
    await openSolve("home", "windows_disk", () => api.prepare_cleaning());
  },
  lookPrograms: () => {
    const choice = S.solve, { from, fix, chosen } = choice, names = [...chosen];
    return openSolve(from, fix, () => (from === "home" ? api.prepare_cleaning(names) : api.prepare_solution(fix, names)), choice);
  },
  undoSolution: (target) => {
    const known = [...S.home.unfinished, ...(S.history || [])].find((o) => o.id === target.value);
    return openSolve(S.screen === "solve" ? S.solve.from : "history", known?.fix || S.solve.fix, () => api.prepare_undo(target.value));
  },
  askSolve: () => { S.solve.phase = "ask"; draw(false); focusOn("notYet"); },
  notYet: () => { S.solve.phase = "preview"; draw(false); focusOn("askSolve"); },
  /* From the preview, back to the choice. From there, to where it began. */
  leaveSolve: () => {
    const { choice, from } = S.solve;
    if (choice) { S.solve = choice; return go("solve"); }
    return from === "home" ? ACTIONS.home() : TECH_ACTIONS[from]();
  },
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
    try { [mine.answer] = await Promise.all([answer, tell()]); } finally { mine.phase = "done"; S.pc = null; }  // Home reads the free space again.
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
  settings: () => openOptions(S.wrong?.size ? "tests" : "general"),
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
  program: (field) => {
    S.solve.chosen[field.checked ? "add" : "delete"](field.value);
    if (choosingPlaces()) draw(false);
    else root.querySelector("[data-do=lookPrograms]").disabled = !S.solve.chosen.size;
  },
  solutions: async (field) => {
    S.options.solutions = field.value;
    const r = await api.set_solutions(field.value);
    S.home = await api.home();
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

root.addEventListener("input", guard(async ({ target }) => { if (target.name === "find") { S.query = target.value; showHits(); } }));
root.addEventListener("focusin", ({ target }) => { if (S.query && !target.closest(".find")) showHits(false); else if (target.name === "find") showHits(); });
document.addEventListener("pointerdown", ({ target }) => { if (!target.closest(".find")) showHits(false); });
window.addEventListener("resize", drawTree);
root.addEventListener("toggle", ({ target }) => S.open?.[target.open ? "add" : "delete"](target.dataset.name), true);
/* The arrows go through the tabs, the lists and what the search found. */
const ARROWS = { ArrowLeft: -1, ArrowRight: 1, ArrowUp: -1, ArrowDown: 1 };
const withArrows = (event) => {
  const from = event.target, step = ARROWS[event.key], sideways = ["ArrowLeft", "ArrowRight"].includes(event.key);
  const field = from.name === "find", tab = from.getAttribute("role") === "tab";
  const group = field ? document.getElementById("hits") : from.closest(tab ? ".tabs" : ".hits, .list, .rows");
  if (!group || (tab || field ? tab !== sideways : sideways || !from.matches(".row[data-do]"))) return;
  const all = [...group.querySelectorAll(tab ? "[role=tab]" : ".row[data-do]")], at = all.indexOf(from);
  const next = field ? (step > 0 ? all[0] : null) : tab ? all[(at + step + all.length) % all.length] : all[at + step];
  if (next || at >= 0) event.preventDefault();
  if (!next) return group.id === "hits" && step < 0 && !field ? root.querySelector("[name=find]").focus() : undefined;
  next.focus();
  if (tab || next.dataset.do === "item") next.click();
};
document.addEventListener("keydown", (event) => {
  const field = root.querySelector("[name=find]"), hits = document.getElementById("hits");
  if (event.ctrlKey && event.key.toLowerCase() === "k" && field && !field.disabled) { event.preventDefault(); field.focus(); field.select(); return; }
  if (ARROWS[event.key]) return withArrows(event);
  if (event.key === "Enter" && event.target === field) return hits.querySelector("button")?.click();
  if (event.key !== "Escape") return;
  if (hits && !hits.hidden) { field.focus(); S.query = field.value = ""; return showHits(false); }
  if (running() && S.asking) TECH_ACTIONS.keep();
  if (S.screen === "settings" && S.resetting) TECH_ACTIONS.keepTests();
  if (S.screen === "solve" && S.solve.phase === "ask") TECH_ACTIONS.notYet();
});

/* The menu waits while there is a scan, so none is left running out of sight. */
const solving = () => S.screen === "solve" && S.solve.phase === "running";
const IN = { clean: ["cleanOff"], fixes: ["fixes", "history"], settings: ["settings", "faults"], diagnosis: ["scan", "scanning", "results", "problem"] };
const openMenu = () => {
  const screen = S.screen === "solve" ? { home: "cleanOff" }[S.solve.from] || S.solve.from : S.screen;
  return Object.keys(IN).find((name) => IN[name].includes(screen)) || screen;
};

/* The first run and the failure notice look like the client's: nothing else to do there. */
const dense = (view) => `<div class="console"><div class="side">${brand()}<nav aria-label="${t("home.menu")}">${MENU.map(([name, code]) =>
  `<button data-do="${name}"${openMenu() === name ? ' aria-current="page"' : ""}${running() || solving() ? " disabled" : ""}>${icon(code)}${t(`home.menu_${name}`)}</button>`).join("")}</nav>
  <footer>${t("mode.title")}: ${t(`mode.${S.home.mode}`)}<br>${t("home.level")}: ${t(`home.${S.home.level}`)}<br>${S.home.admin ? `${t("home.admin")}<br>` : ""}${esc(boot.languages[boot.language])}, v${esc(boot.version)}</footer></div><main>${search()}${view.main}</main></div>`;

/* The search may be in use when the screen is drawn again. */
const drawn = () => {
  root.querySelector(".now")?.scrollIntoView({ block: "nearest" });
  drawTree();
  const field = document.activeElement;
  if (field?.name !== "find") return;
  field.setSelectionRange(field.value.length, field.value.length);
  showHits();
};

S.query = "";
S.scanTab = "symptoms";
launch({
  home: async () => { S.home = await api.home(); if (S.found) S.fixes = await api.solutions(); go("home"); if (!S.pc) readPc(); },
  frame: (view) => (S.screen === "first" || S.screen === "failure" ? `<div class="wide">${wide(view)}</div>` : dense(view)),
  drawn,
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
