"use strict";
/* Window of the client edition (design A2). It has no cause, no steps to fix and no levels. */

const SYMPTOMS = [["no_internet", "E774"], ["slow_pc", "EC4A"], ["low_disk", "EDA2"], ["apps_closing", "E71D"], ["no_audio", "E74F"], ["not_sure", "E897"]];

const sample = (show = S.result.sample) => (show ? `<p class="sample">${t("app.sample")}</p>` : "");
const scanStopped = () => S.result.problems.some((p) => p.step === "scan");
const programError = () => (S.result.problems.length ? link("problem", scanStopped() ? "failure.link_scan" : "failure.link") : "");
const found = ({ to_review: n, skipped }) => t(n === 0 ? "done.none" : n === 1 ? "done.one" : "done.many", { n }) + (skipped ? ` ${t("done.skipped", { n: skipped })}` : "");

/* On an offline PC, saving comes first because email cannot go out. */
const share = (offline) => {
  const save = button("save", "done.save", { icon: ICON.save, main: offline });
  const mail = button("email", "done.email", { icon: ICON.mail, main: !offline });
  return offline ? save + mail : mail + save;
};
const steps = (items) => `<ol class="todo">${items.map((html, n) => `<li><span>${n + 1}</span><div>${html}</div></li>`).join("")}</ol>`;

const CLIENT_SCREENS = {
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
    <section class="sheet" tabindex="0" aria-label="${t("report.title")}"><h2>${t(`symptom.${S.result.symptom}`)}</h2>${S.result.sample ? `<p class="st warning">${t("app.sample")}</p>` : ""}<p>${t("report.hidden")}</p>${S.result.problems.length ? `<p class="st warning">${t("report.problem", { codes: S.result.problems.map((p) => p.code).join(", ") })}</p>` : ""}
    <table><thead><tr><th>${t("report.check")}</th><th>${t("report.data")}</th><th>${t("report.result")}</th></tr></thead><tbody>${S.result.checks.map((c) =>
      `<tr><td>${t(`check.${c.name}`)}</td><td class="muted">${t(`data.${c.data}`, c.values)}</td><td><span class="st ${c.status}">${icon(ICON[c.status])}${t(`status.${c.status}`)}</span></td></tr>`).join("")}</tbody></table></section>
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

  /* Only one check stopped, or the whole scan. */
  problem: () => ({ step: 3, settings: true, top: true, main: back() + (scanStopped() ? failureView("failure.title_scan", "failure.lead", S.result.problems) : failureView("failure.title_check", "failure.lead_check", S.result.problems)) }),
};

const CLIENT_ACTIONS = {
  retry: start,
  cancel: async () => { clearTimeout(timer); S.result = await api.cancel_scan(); edition.finished(); },
  email: async () => { const r = await api.send_email(); if (saved(r)) go(r.opened ? "email" : "fallback"); },
  copy: () => copy(boot.email, "fallback.copied"),
  preview: () => { S.back = S.screen; go("preview"); },
  settings: () => { S.backSettings = S.screen; go("settings"); },
  fallback: () => go("fallback"),
  problem: () => { S.back = S.screen; go("problem"); },
  back: () => go(S.screen === "settings" ? S.backSettings : S.back),
};

/* Brand and steps on the left, one task on the right. */
const frame = (view) => {
  const steps = ["choose", "check", "done"].map((name, k) => {
    const n = k + 1;
    return n < view.step ? `<li><span>${icon(ICON.check)}</span>${t(`step.${name}`)}</li>` : `<li${n === view.step ? ' aria-current="step"' : ""}><span>${n}</span>${t(`step.${name}`)}</li>`;
  }).join("");
  return `<aside><img src="mark-${boot.theme}.png" alt="Cruz Tech Support"><b>CruzDiag</b>${view.step ? `<ol class="steps">${steps}</ol>` : ""}${view.aside || ""}${view.settings ? `<div class="foot"><button data-do="settings">${t("settings.title")}</button></div>` : ""}</aside><main class="${view.top ? "top" : ""}">${view.main}</main>`;
};

launch({
  home: "choose",
  frame,
  finished: () => go(S.result.complete ? "done" : "incomplete"),
  screens: CLIENT_SCREENS,
  actions: CLIENT_ACTIONS,
});
