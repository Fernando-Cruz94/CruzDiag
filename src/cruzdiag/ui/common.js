"use strict";
/* What the windows of both editions share. Every visible text comes from the catalogs (t).
   Each edition adds its own screens and actions, and starts with launch(). */

const root = document.getElementById("app");
const S = { screen: "", symptom: "", result: null, progress: null, saved: null, message: null, accepted: false, back: "", mode: "quick" };
let boot, api, timer, edition;

const ICON = { check: "E73E", back: "E72B", eye: "E890", pc: "E977", mail: "E715", save: "E74E", retry: "E72C", ok: "E73E", warning: "E7BA", critical: "E711", not_tested: "E738", skipped: "E893" };

const esc = (value) => String(value).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
// {month:02} fills with zeros up to two digits, the same as Python does.
const fill = (text, values) => text.replace(/\{(\w+)(?::0(\d))?\}/g, (_, name, width) => String(values[name]).padStart(width || 0, "0"));
const t = (key, values = {}) => {
  const text = boot.texts[boot.language][key];
  if (text === undefined) throw new Error(`Missing text: ${key}`);
  return esc(fill(text, values));
};
const icon = (code) => `<i class="i" aria-hidden="true">&#x${code};</i>`;
const button = (action, key, { icon: code, main, disabled } = {}) =>
  `<button class="btn${main ? " main" : ""}" data-do="${action}"${disabled ? " disabled" : ""}>${code ? icon(code) : ""}${t(key)}</button>`;
const link = (action, key) => `<button class="link" data-do="${action}">${t(key)}</button>`;
const title = (key) => `<h1 tabindex="-1">${t(key)}</h1>`;
const back = () => `<button class="back" data-do="back">${icon(ICON.back)}${t("app.back")}</button>`;
const message = () => `<p class="msg${S.message?.bad ? " bad" : ""}" role="status">${S.message ? esc(S.message.text) : ""}</p>`;
const say = (text, bad = false) => { S.message = { text, bad }; draw(false); root.querySelector(".msg")?.scrollIntoView({ block: "nearest" }); };
const plain = (key, values = {}) => fill(boot.texts[boot.language][key], values);

const radios = (name, key, options, chosen) => `<fieldset class="lang"><legend>${t(key)}</legend>${Object.entries(options).map(([value, text]) =>
  `<label><input type="radio" name="${name}" value="${value}"${value === chosen ? " checked" : ""}>${text}</label>`).join("")}</fieldset>`;
const language = () => radios("lang", "settings.language", boot.languages, boot.language);
const about = () => `<section class="group"><h2>${t("settings.about")}</h2><dl class="data" style="margin-top:12px">${[["program", "CruzDiag"], ["version", boot.version], ["made_by", "Cruz Tech Support"]].map(([k, v]) =>
  `<div><dt>${t(`settings.${k}`)}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl><p style="margin-top:12px">${link("notices", "settings.notices")}</p><p style="margin-top:6px">${link("faults", "failure.all")}</p></section>`;

/* Which PC it is. Hidden names never arrive here. */
const nameOf = (value) => (S.result.identity.hidden ? t("identity.hidden") : value ? esc(value) : t("identity.unknown"));
const modelOf = ({ model, board }) => (!model ? t("identity.unknown") : board ? t("identity.board", { name: model }) : esc(model));
const who = () => {
  const { pc, user, model, board } = S.result.identity;
  return `<dl class="who">${[["pc", nameOf(pc)], ["user", nameOf(user)], ["model", modelOf({ model, board })]].map(([key, html]) =>
    `<div><dt>${t(`identity.${key}`)}</dt><dd>${html}</dd></div>`).join("")}</dl>`;
};
const hideNames = () => `<label class="agree names"><input type="checkbox" name="names" value="names"${S.result.identity.hidden ? " checked" : ""}>${t("identity.hide")}</label>`;

/* The lists that Windows wrote down, the same as in the report. */
const evidence = () => S.result.details.map(({ title: heading, rows }) => `<h3>${t(heading)}</h3><dl class="lists">${rows.map(({ name, label, data, values }) =>
  `<dt>${name ? esc(name) : t(label)}</dt><dd>${t(data, values)}</dd>`).join("")}</dl>`).join("");

/* Frame with the brand on the left and one task on the right. */
const brand = () => `<img src="mark-${boot.theme}.png" alt="Cruz Tech Support"><b>CruzDiag</b>`;
const wide = (view) => `<aside>${brand()}${view.aside || ""}</aside><main class="${view.top ? "top" : ""}">${view.main}</main>`;

const box = (text, action, key) => `<div class="box"><code>${esc(text)}</code>${link(action, key)}</div>`;

/* One crash report. The other edition may have written it, with a check that has no text here. */
const problemRows = (p) => {
  const where = ["check", "where"].map((group) => `${group}.${p.step}`).find((key) => boot.texts.en[key]);
  return `<dl class="data">${[
    ["failure.what", `<b>${t(`cause.${p.cause}`)}</b> (${esc(p.kind)})<br><span class="muted">${t(`cause.${p.cause}_do`)}</span>`],
    ["failure.step", where ? t(where) : esc(p.step)],
    ...(p.place ? [["failure.place", `<code>${esc(p.place)}</code>`]] : []),
    ...(p.screen ? [["failure.screen", esc(p.screen)]] : []),
    ...(p.last ? [["failure.last", esc(p.last)]] : []),
    ["failure.code", `<code>${esc(p.code)}</code>`], ["failure.count", p.count],
  ].map(([key, html]) => `<div><dt>${t(key)}</dt><dd>${html}</dd></div>`).join("")}</dl>`;
};

/* Every crash report of this PC, to give all of them to whoever fixes the program. */
const faultsView = () => `${back()}${title("failure.all")}<p class="lead">${t(S.faults.length ? "failure.all_lead" : "failure.none")}</p>
    ${S.faults.length ? `<div class="acts">${button("copyFaults", "failure.copy_all", { main: true })}${button("saveFaults", "failure.save_all", { icon: ICON.save })}${button("crashes", "failure.open")}</div>` : ""}${message()}
    ${S.faults.map(problemRows).join("")}<p class="note">${t("failure.local")}</p>`;

const failureView = (heading, lead, problems, home = "") => {
  const notWritten = problems.find((p) => p.write_error)?.write_error;
  return `${title(heading)}<p class="lead">${t(lead)}</p><p class="note">${t("failure.note")}</p>${problems.map(problemRows).join("")}
    <p class="note${notWritten ? " bad" : ""}">${notWritten ? t("failure.not_written", { reason: notWritten }) : t("failure.local")}</p>
    ${problems.length ? `<div class="acts">${home}${notWritten ? "" : button("crashes", "failure.open")}${button("saveProblem", "failure.save", { icon: ICON.save })}${button("copyProblem", "failure.copy")}</div>` : `<div class="acts">${home}</div>`}${message()}`;
};

/* An error inside CruzDiag during a scan. Only one check stopped, or the whole scan. */
const scanStopped = () => S.result.problems.some((p) => p.step === "scan");
const programError = () => (S.result.problems.length ? link("problem", scanStopped() ? "failure.link_scan" : "failure.link") : "");
const problemView = () => back() + (scanStopped() ? failureView("failure.title_scan", "failure.lead", S.result.problems) : failureView("failure.title_check", "failure.lead_check", S.result.problems));

const left = (p) => (p.seconds_left < 120 ? t("scanning.left", { seconds: p.seconds_left }) : t("scanning.minutes_left", { minutes: Math.round(p.seconds_left / 60) }));
const progress = (p) => `<div class="bar" role="progressbar" aria-valuemin="0" aria-valuemax="${p.total}" aria-valuenow="${p.done}" aria-label="${t("scanning.progress")}">${Array.from({ length: p.total }, (_, n) => `<i class="${n < p.done ? "done" : n === p.done ? "now" : ""}"></i>`).join("")}</div>
    <p class="count"><b>${t("scanning.count", { n: Math.min(p.done + 1, p.total), total: p.total })}</b><span class="muted" id="left">${left(p)}</span></p>`;

/* Screens and actions of both editions. */
const SCREENS = {
  first: () => ({ aside: language(), main: `${title("first.title")}<p class="lead">${t("first.lead")}</p>
    <ul class="facts">${[["read", ICON.eye], ["name", ICON.pc], ["send", ICON.mail]].map(([k, c]) =>
      `<li>${icon(c)}<div><b>${t(`first.${k}`)}</b><span class="muted">${t((k === "read" && edition.reads) || `first.${k}_text`)}</span></div></li>`).join("")}</ul>
    <label class="agree"><input type="checkbox" name="agree"${S.accepted ? " checked" : ""}>${t("first.agree")}</label>
    <div class="acts">${button("accept", "first.continue", { main: true, disabled: !S.accepted })}</div>${message()}` }),

  faults: () => ({ top: true, main: faultsView() }),

  failure: () => ({ main: failureView("failure.title", "failure.lead", S.failure, button("home", "failure.home", { main: true })) }),
};

function draw(focusTitle = true) {
  const view = edition.screens[S.screen]();
  const active = mark(document.activeElement);
  /* A list keeps its place when the same screen is drawn again. */
  const places = focusTitle ? [] : [...root.querySelectorAll("[data-keep]")].map((e) => [e.dataset.keep, e.scrollTop]);
  const atTitle = document.activeElement?.tagName === "H1";
  document.documentElement.lang = boot.language;
  root.classList.toggle("enter", focusTitle);
  root.innerHTML = edition.frame(view);
  for (const e of root.querySelectorAll("[data-keep]")) e.scrollTop = places.find(([name]) => name === e.dataset.keep)?.[1] || 0;
  if (focusTitle || atTitle) root.querySelector("h1").focus();
  else focusOn(active);
  edition.drawn?.();
}
/* What tells one button or field from the others. Two groups may have the same value. */
const mark = (e) => (e?.dataset?.do ? e.dataset.do + (e.value ? `=${e.value}` : "") : "") || (e?.name && `${e.name}=${e.value}`);
const focusOn = (name) => name && [...root.querySelectorAll("[data-do], input, textarea")].find((e) => mark(e) === name)?.focus();
const go = (screen) => { S.message = null; S.screen = screen; draw(); };

let generation = 0;
const schedule = (id) => setTimeout(guard(() => watch(id)), 250);
async function watch(id) {
  const p = await api.progress();
  if (id !== generation || S.screen !== "scanning") return;
  if (!p.running) {
    const result = await api.result();
    if (id !== generation) return;
    S.result = result;
    return edition.finished();
  }
  if (p.done !== S.progress.done) { S.progress = p; draw(false); }
  else if (p.part) { Object.assign(S.progress, { part: p.part, seconds_left: p.seconds_left }); edition.moved?.(); }
  timer = schedule(id);
}
async function stopScan() {
  generation++;
  clearTimeout(timer);
  S.result = await api.cancel_scan();
  await edition.finished();
}
async function follow(progress) {
  S.progress = progress;
  go("scanning");
  timer = schedule(++generation);
}
const start = async () => follow(await api.start_scan(S.symptom, S.mode));
const saved = (r) => { if (!r.ok) { say(plain("done.save_error", { reason: r.reason }), true); return false; } S.saved = r; return true; };

/* Windows can refuse the clipboard, for example when another window is in front. */
const copy = async (text, done) => {
  try { await navigator.clipboard.writeText(text); } catch { return say(plain("app.copy_error"), true); }
  say(plain(done));
};

const ACTIONS = {
  accept: async () => { const r = await api.accept(); boot.accepted = true; await edition.home(); if (!r.ok) say(plain("settings.not_saved", { reason: r.reason }), true); },
  start,
  save: async () => { const r = await api.save_report(); if (saved(r)) say(plain("done.saved", { path: `${r.folder}\\${r.name}` })); },
  folder: async () => { const r = await api.open_folder(); if (!r.ok) say(r.reason, true); },
  problem: () => { S.back = S.screen; go("problem"); },
  crashes: async () => { const r = await api.open_crashes(); if (!r.ok) say(r.reason, true); },
  notices: async () => { const r = await api.open_notices(); if (!r.ok) say(plain("settings.notices_error", { reason: r.reason }), true); },
  saveProblem: async () => { const r = await api.save_problem(); say(r.ok ? plain("done.saved", { path: `${r.folder}\\${r.name}` }) : plain("done.save_error", { reason: r.reason }), !r.ok); },
  faults: async () => { S.faults = await api.crash_reports(); S.backFaults = S.screen; go("faults"); },
  copyFaults: async () => copy(await api.problem_text(true), "failure.copied"),
  saveFaults: async () => { const r = await api.save_problem(true); say(r.ok ? plain("done.saved", { path: `${r.folder}\\${r.name}` }) : plain("done.save_error", { reason: r.reason }), !r.ok); },
  copyProblem: async () => copy(await api.problem_text(), "failure.copied"),
  home: () => (boot.accepted ? edition.home() : go("first")),
};

/* What a change in a field does, by the name of the field. */
const CHANGES = {
  agree: (field) => { S.accepted = field.checked; draw(false); root.querySelector("[name=agree]").focus(); },
  symptom: (field) => { S.symptom = field.value; draw(false); },
  names: async (field) => {
    await api.hide_names(field.checked);
    Object.assign(S.result, await api.result()); // The lists have no names either.
    await edition.renamed?.();
    S.message = null; // The file that was saved had the other names.
    draw(false);
  },
  lang: async (field) => {
    boot.language = field.value;
    const r = await api.set_language(field.value);
    draw(false);
    if (!r.ok) say(plain("settings.not_saved", { reason: r.reason }), true);
  },
};

/* Python writes the crash report. If even that fails, show the screen and do not insist. */
let broken = false;
/* Only file, line and function, with the failure at the end as in Python. */
const callsOf = (stack) => String(stack || "").split("\n").flatMap((text) => {
  const place = /\w+\.js:\d+/.exec(text)?.[0], name = /^\s*at (?:async )?([\w.$<>]+) \(/.exec(text)?.[1];
  return place ? [name ? `${place} ${name}` : place] : [];
}).reverse();
const fail = async (error) => {
  if (broken) return;
  generation++;
  clearTimeout(timer);
  S.failure = [];
  try {
    const calls = callsOf(error?.stack);
    S.failure = await api.window_failed(String(error?.name), String(error?.message ?? error), calls[calls.length - 1]?.split(" ")[0] || "", calls, S.screen);
  } catch { /* The failure screen can still offer a way back. */ }
  try { if (boot) go("failure"); } catch { broken = true; }
};
const guard = (work) => async (...args) => { try { await work(...args); } catch (error) { fail(error); } };

/* No double clicks while the answer arrives. The button is not disabled for that, because then
   it loses the focus, and who uses the keyboard, the place. */
const waiting = new WeakSet();
root.addEventListener("click", guard(async (event) => {
  const target = event.target.closest("[data-do]");
  if (!target || target.disabled || waiting.has(target)) return;
  waiting.add(target);
  try { await edition.actions[target.dataset.do](target); } finally { waiting.delete(target); }
}));
root.addEventListener("change", guard(async ({ target }) => edition.changes[target.name]?.(target)));

/* What fails outside a button, or in a promise that nobody waits for, is also written down. */
window.addEventListener("error", (event) => fail(event.error ?? new Error(event.message)));
window.addEventListener("unhandledrejection", (event) => fail(event.reason));
/* A file dropped here would replace this page, and a page can call CruzDiag. */
for (const name of ["dragover", "drop"]) window.addEventListener(name, (event) => event.preventDefault());

/* own: home() opens its main screen, frame(view), finished(), screens and actions. drawn(), renamed(), moved() and reads,
   its own text about what it does to the PC, are optional. */
function launch(own) {
  edition = { ...own, screens: { ...SCREENS, ...own.screens }, actions: { ...ACTIONS, ...own.actions }, changes: { ...CHANGES, ...own.changes } };
  const begin = guard(async () => {
    api = window.pywebview.api;
    boot = await api.boot();
    document.documentElement.dataset.theme = boot.theme;
    await edition.actions.home();
    if (boot.restored) say(plain("settings.restored"), true);
    else if (boot.closed && boot.accepted) say(plain("failure.closed"), true);
  });
  if (window.pywebview?.api?.boot) begin();
  else window.addEventListener("pywebviewready", begin);
}
