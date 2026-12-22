"use strict";
/* Client interface. Every visible text comes from the catalogs (t). */

const root = document.getElementById("app");
const S = { screen: "", symptom: "", result: null, progress: null, saved: null, message: null, accepted: false, back: "choose" };
let boot, api, timer;

const ICON = { check: "E73E", back: "E72B", eye: "E890", lock: "E72E", mail: "E715", save: "E74E", retry: "E72C", ok: "E73E", warning: "E7BA", critical: "E711", not_tested: "E738", skipped: "E893" };
const SYMPTOMS = [["no_internet", "E774"], ["slow_pc", "EC4A"], ["low_disk", "EDA2"], ["apps_closing", "E71D"], ["no_audio", "E74F"], ["not_sure", "E897"]];
const STATUS_CLASS = { ok: "ok", warning: "warn", critical: "crit", not_tested: "none", skipped: "skip" };

const esc = (value) => String(value).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);
const t = (key, values = {}) => {
  const text = boot.texts[boot.language][key];
  if (text === undefined) throw new Error(`Missing text: ${key}`);
  return esc(text.replace(/\{(\w+)\}/g, (_, name) => values[name]));
};
const icon = (code) => `<i class="i" aria-hidden="true">&#x${code};</i>`;
const button = (action, key, { icon: code, main, disabled } = {}) =>
  `<button class="btn${main ? " main" : ""}" data-do="${action}"${disabled ? " disabled" : ""}>${code ? icon(code) : ""}${t(key)}</button>`;
const link = (action, key) => `<button class="link" data-do="${action}">${t(key)}</button>`;
const title = (key) => `<h1 tabindex="-1">${t(key)}</h1>`;
const back = () => `<button class="back" data-do="back">${icon(ICON.back)}${t("app.back")}</button>`;
const message = () => `<p class="msg${S.message?.bad ? " bad" : ""}" role="status">${S.message ? esc(S.message.text) : ""}</p>`;
const sample = (show = S.result.sample) => (show ? `<p class="sample">${t("app.sample")}</p>` : "");
const scanStopped = () => S.result.problems.some((p) => p.step === "scan");
const programError = () => (S.result.problems.length ? link("problem", scanStopped() ? "failure.link_scan" : "failure.link") : "");
const found = ({ to_review: n, skipped }) => t(n === 0 ? "done.none" : n === 1 ? "done.one" : "done.many", { n }) + (skipped ? ` ${t("done.skipped", { n: skipped })}` : "");
const say = (text, bad = false) => { S.message = { text, bad }; draw(false); root.querySelector(".msg")?.scrollIntoView({ block: "nearest" }); };
const plain = (key, values = {}) => boot.texts[boot.language][key].replace(/\{(\w+)\}/g, (_, name) => values[name]);

const language = () => `<fieldset class="lang"><legend>${t("settings.language")}</legend>${[["en", "English"], ["es", "Español"]].map(([code, name]) =>
  `<label><input type="radio" name="lang" value="${code}"${boot.language === code ? " checked" : ""}>${name}</label>`).join("")}</fieldset>`;

/* On an offline PC, saving comes first because email cannot go out. */
const share = (offline) => {
  const save = button("save", "done.save", { icon: ICON.save, main: offline });
  const mail = button("email", "done.email", { icon: ICON.mail, main: !offline });
  return offline ? save + mail : mail + save;
};
const steps = (items) => `<ol class="todo">${items.map((html, n) => `<li><span>${n + 1}</span><div>${html}</div></li>`).join("")}</ol>`;
const box = (text, action, key) => `<div class="box"><code>${esc(text)}</code>${link(action, key)}</div>`;

const failureView = (heading, lead, problems, home = "") => {
  const notWritten = problems.find((p) => p.write_error)?.write_error;
  return `${title(heading)}<p class="lead">${t(lead)}</p><p class="note">${t("failure.note")}</p>${problems.map((p) => `<dl class="data">${[
    ["failure.what", `<b>${t(`cause.${p.cause}`)}</b> (${esc(p.kind)})<br><span class="muted">${t(`cause.${p.cause}_do`)}</span>`],
    ["failure.step", t(boot.texts.en[`check.${p.step}`] ? `check.${p.step}` : `where.${p.step}`)],
    ["failure.code", `<code>${esc(p.code)}</code>`], ["failure.count", p.count],
  ].map(([key, html]) => `<div><dt>${t(key)}</dt><dd>${html}</dd></div>`).join("")}</dl>`).join("")}
    <p class="note${notWritten ? " bad" : ""}">${notWritten ? t("failure.not_written", { reason: notWritten }) : t("failure.local")}</p>
    ${problems.length ? `<div class="acts">${home}${notWritten ? "" : button("crashes", "failure.open")}${button("saveProblem", "failure.save", { icon: ICON.save })}${button("copyProblem", "failure.copy")}</div>` : `<div class="acts">${home}</div>`}${message()}`;
};

const SCREENS = {
  first: () => ({ aside: language(), main: `${title("first.title")}<p class="lead">${t("first.lead")}</p>
    <ul class="facts">${[["read", ICON.eye], ["hide", ICON.lock], ["send", ICON.mail]].map(([k, c]) =>
      `<li>${icon(c)}<div><b>${t(`first.${k}`)}</b><span class="muted">${t(`first.${k}_text`)}</span></div></li>`).join("")}</ul>
    <label class="agree"><input type="checkbox" id="agree"${S.accepted ? " checked" : ""}>${t("first.agree")}</label>
    <div class="acts">${button("accept", "first.continue", { main: true, disabled: !S.accepted })}</div>${message()}` }),

  choose: () => ({ step: 1, settings: true, main: `${title("choose.title")}<p class="lead">${t("choose.lead")}</p>
    <div class="opts" role="radiogroup" aria-label="${t("choose.title")}">${SYMPTOMS.map(([name, code]) =>
      `<label class="opt">${icon(code)}<span><b>${t(`symptom.${name}`)}</b><small>${t(`symptom.${name}_text`)}</small></span><input type="radio" name="symptom" value="${name}"${S.symptom === name ? " checked" : ""}></label>`).join("")}</div>
    <div class="start"><p><b>${S.symptom ? t("choose.time", { seconds: boot.estimates[S.symptom] }) : t("choose.pick")}</b><span class="muted">${t("choose.safe")}</span></p>${button("start", "choose.start", { main: true, disabled: !S.symptom })}</div><p class="sample">${t("choose.sample")}</p>${S.message ? message() : ""}` }),

  scanning: () => {
    const p = S.progress;
    return { step: 2, main: `${title("scanning.title")}<p class="lead" role="status">${t(`doing.${p.current}`)}</p>
    <div class="bar" role="progressbar" aria-valuemin="0" aria-valuemax="${p.total}" aria-valuenow="${p.done}" aria-label="${t("scanning.progress")}">${Array.from({ length: p.total }, (_, n) => `<i class="${n < p.done ? "done" : n === p.done ? "now" : ""}"></i>`).join("")}</div>
    <p class="count"><b>${t("scanning.count", { n: Math.min(p.done + 1, p.total), total: p.total })}</b><span class="muted">${t("scanning.left", { seconds: p.seconds_left })}</span></p>
    <p class="note">${t("scanning.note")}</p><div class="acts">${button("cancel", "scanning.cancel")}</div>${sample(boot.samples.includes(S.symptom))}` };
  },

  done: () => {
    const { offline } = S.result;
    return { step: 3, settings: true, main: `${title("done.title")}<p class="lead">${found(S.result)}</p>
    <p class="note">${t(offline ? "done.offline" : "done.note")}</p><div class="acts">${share(offline)}</div>${link("preview", "done.preview")}${programError()}${message()}${sample()}` };
  },

  incomplete: () => ({ step: 3, settings: true, main: `${title("incomplete.title")}<p class="lead">${t("incomplete.count", { done: S.result.completed, total: S.result.total })}</p>
    <p class="note">${t("incomplete.note")}</p><div class="acts">${button("retry", "incomplete.retry", { icon: ICON.retry, main: true })}${button("email", "done.email", { icon: ICON.mail })}${button("save", "done.save", { icon: ICON.save })}</div>${link("preview", "done.preview")}${programError()}${message()}${sample()}` }),

  preview: () => ({ step: 3, settings: true, top: true, main: `${back()}${title("report.title")}<p class="note" style="margin-top:6px">${t("report.lead")}</p>
    <section class="sheet" tabindex="0" aria-label="${t("report.title")}"><h2>${t(`symptom.${S.result.symptom}`)}</h2>${S.result.sample ? `<p class="st warn">${t("app.sample")}</p>` : ""}<p>${t("report.hidden")}</p>${S.result.problems.length ? `<p class="st warn">${t("report.problem", { codes: S.result.problems.map((p) => p.code).join(", ") })}</p>` : ""}
    <table><thead><tr><th>${t("report.check")}</th><th>${t("report.data")}</th><th>${t("report.result")}</th></tr></thead><tbody>${S.result.checks.map((c) =>
      `<tr><td>${t(`check.${c.name}`)}</td><td class="muted">${t(`data.${c.data}`, c.values)}</td><td><span class="st ${STATUS_CLASS[c.status]}">${icon(ICON[c.status])}${t(`status.${c.status}`)}</span></td></tr>`).join("")}</tbody></table></section>
    <div class="acts fixed">${share(S.result.offline)}</div>${S.message ? message() : ""}` }),

  email: () => ({ step: 3, settings: true, main: `${title("email.title")}<p class="lead">${t("email.not_sent")}</p><p class="note">${t("email.note")}</p>
    ${steps([`<b>${t("email.attach")}</b><span class="muted">${t("email.attach_text")}</span>${box(S.saved.name, "folder", "email.folder")}`,
      `<b>${t("email.press")}</b><span class="muted">${t("email.press_text")}</span>`])}${link("fallback", "email.failed")}${S.message ? message() : ""}` }),

  fallback: () => ({ step: 3, settings: true, main: `${title("fallback.title")}<p class="lead">${t("fallback.lead")}</p>
    ${steps([`<b>${t("fallback.open")}</b><span class="muted">${t("fallback.open_text")}</span>${box(boot.email, "copy", "fallback.copy")}`,
      `<b>${t("fallback.attach")}</b>${box(S.saved.name, "folder", "email.folder")}`,
      `<b>${t("fallback.press")}</b><span class="muted">${t("email.not_sent")}</span>`])}${S.message ? message() : ""}` }),

  settings: () => ({ top: true, main: `${back()}${title("settings.title")}<div class="group">${language()}</div>
    <section class="group"><h2>${t("settings.about")}</h2><dl class="data" style="margin-top:12px">${[["program", "CruzDiag"], ["version", boot.version], ["made_by", "Cruz Tech Support"]].map(([k, v]) =>
      `<div><dt>${t(`settings.${k}`)}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl></section>${S.message ? message() : ""}` }),

  /* The whole window stopped (failure) or only one check did (problem). */
  failure: () => ({ main: failureView("failure.title", "failure.lead", S.failure, button("home", "failure.home", { main: true })) }),
  problem: () => ({ step: 3, settings: true, top: true, main: back() + (scanStopped() ? failureView("failure.title_scan", "failure.lead", S.result.problems) : failureView("failure.title_check", "failure.lead_check", S.result.problems)) }),
};

function draw(focusTitle = true) {
  const view = SCREENS[S.screen]();
  const active = document.activeElement?.dataset?.do || document.activeElement?.value;
  document.documentElement.lang = boot.language;
  const names = ["choose", "check", "done"];
  const list = view.step ? `<ol class="steps">${names.map((name, k) => {
    const n = k + 1;
    return n < view.step ? `<li><span>${icon(ICON.check)}</span>${t(`step.${name}`)}</li>` : `<li${n === view.step ? ' aria-current="step"' : ""}><span>${n}</span>${t(`step.${name}`)}</li>`;
  }).join("")}</ol>` : "";
  root.innerHTML = `<aside><img src="mark-${boot.theme}.png" alt="Cruz Tech Support"><b>CruzDiag</b>${list}${view.aside || ""}${view.settings ? `<div class="foot"><button data-do="settings">${t("settings.title")}</button></div>` : ""}</aside><main class="${view.top ? "top" : ""}">${view.main}</main>`;
  if (focusTitle) root.querySelector("h1").focus();
  else if (active) [...root.querySelectorAll("[data-do], input")].find((e) => (e.dataset.do || e.value) === active)?.focus();
}
const go = (screen) => { S.message = null; S.screen = screen; draw(); };
const showResult = () => go(S.result.complete ? "done" : "incomplete");

async function watch() {
  const p = await api.progress();
  if (S.screen !== "scanning") return;
  if (!p.running) { S.result = await api.result(); return showResult(); }
  if (p.done !== S.progress.done) { S.progress = p; draw(false); }
  timer = setTimeout(guard(watch), 250);
}
async function start() {
  S.progress = await api.start_scan(S.symptom);
  go("scanning");
  timer = setTimeout(guard(watch), 250);
}
const saved = (r) => { if (!r.ok) { say(plain("done.save_error", { reason: r.reason }), true); return false; } S.saved = r; return true; };

/* Windows can refuse the clipboard, for example when another window is in front. */
const copy = async (text, done) => {
  try { await navigator.clipboard.writeText(text); } catch { return say(plain("app.copy_error"), true); }
  say(plain(done));
};

const ACTIONS = {
  accept: async () => { const r = await api.accept(); boot.accepted = true; go("choose"); if (!r.ok) say(plain("settings.not_saved", { reason: r.reason }), true); },
  start, retry: start,
  cancel: async () => { clearTimeout(timer); S.result = await api.cancel_scan(); showResult(); },
  save: async () => { const r = await api.save_report(); if (saved(r)) say(plain("done.saved", { path: `${r.folder}\\${r.name}` })); },
  email: async () => { const r = await api.send_email(); if (saved(r)) go(r.opened ? "email" : "fallback"); },
  folder: async () => { const r = await api.open_folder(); if (!r.ok) say(r.reason, true); },
  copy: () => copy(boot.email, "fallback.copied"),
  preview: () => { S.back = S.screen; go("preview"); },
  settings: () => { S.backSettings = S.screen; go("settings"); },
  fallback: () => go("fallback"),
  problem: () => { S.back = S.screen; go("problem"); },
  crashes: async () => { const r = await api.open_crashes(); if (!r.ok) say(r.reason, true); },
  saveProblem: async () => { const r = await api.save_problem(); say(r.ok ? plain("done.saved", { path: `${r.folder}\\${r.name}` }) : plain("done.save_error", { reason: r.reason }), !r.ok); },
  copyProblem: async () => copy(await api.problem_text(), "failure.copied"),
  back: () => go(S.screen === "settings" ? S.backSettings : S.back),
  home: () => go(boot.accepted ? "choose" : "first"),
};
/* Python writes the crash report. If even that fails, show the screen and do not insist. */
const fail = async (error) => {
  console.error(error);
  clearTimeout(timer);
  S.failure = [];
  try {
    const line = /\w+\.js:\d+/.exec(error?.stack)?.[0] || "";
    S.failure = await api.window_failed(String(error?.name), String(error?.message), line);
  } catch (second) { console.error(second); }
  if (boot) go("failure");
};
const guard = (work) => async (...args) => { try { await work(...args); } catch (error) { fail(error); } };

root.addEventListener("click", guard(async (event) => {
  const target = event.target.closest("[data-do]");
  if (!target || target.disabled) return;
  target.disabled = true; // no double clicks while the answer arrives
  await ACTIONS[target.dataset.do]();
  target.disabled = false;
}));
root.addEventListener("change", guard(async ({ target }) => {
  if (target.id === "agree") { S.accepted = target.checked; draw(false); root.querySelector("#agree").focus(); }
  if (target.name === "symptom") { S.symptom = target.value; draw(false); }
  if (target.name === "lang") {
    boot.language = target.value;
    const r = await api.set_language(target.value);
    draw(false);
    if (!r.ok) say(plain("settings.not_saved", { reason: r.reason }), true);
  }
}));

async function begin() {
  api = window.pywebview.api;
  boot = await api.boot();
  document.documentElement.dataset.theme = boot.theme;
  go(boot.accepted ? "choose" : "first");
  if (boot.restored) say(plain("settings.restored"), true);
}
if (window.pywebview?.api?.boot) guard(begin)();
else window.addEventListener("pywebviewready", guard(begin));
