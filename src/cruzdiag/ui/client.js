"use strict";
/* Window of the client edition (design A2). It has no cause and no steps to fix. */

const SYMPTOMS = [["no_internet", "E774"], ["slow_pc", "EC4A"], ["low_disk", "EDA2"], ["apps_closing", "E71D"], ["no_audio", "E74F"], ["not_sure", "E897"]];

const found = ({ to_review: n, skipped }) => [
  n || !skipped ? t(n === 0 ? "done.none" : n === 1 ? "done.one" : "done.many", { n }) : "",
  skipped ? t("done.skipped", { n: skipped }) : "",
].filter(Boolean).join(" ");

/* On an offline PC, saving comes first because email cannot go out. */
const share = (offline) => {
  const save = button("save", "done.save", { icon: ICON.save, main: offline });
  const mail = button("email", "done.email", { icon: ICON.mail, main: !offline });
  return offline ? save + mail : mail + save;
};
/* The Full mode takes the same time for every symptom, because it does all the checks. */
const seconds = () => (S.mode === "full" ? boot.full_seconds : boot.estimates[S.symptom]);
const modes = () => `<fieldset class="modes"><legend>${t("mode.title")}</legend>${["quick", "full"].map((mode) =>
  `<label><input type="radio" name="mode" value="${mode}"${S.mode === mode ? " checked" : ""}><span><b>${t(`mode.${mode}`)}</b><small>${t(`mode.${mode}_text`)}</small></span></label>`).join("")}</fieldset>`;
const steps = (items) => `<ol class="todo">${items.map((html, n) => `<li><span>${n + 1}</span><div>${html}</div></li>`).join("")}</ol>`;

const CLIENT_SCREENS = {
  choose: () => ({ step: 1, settings: true, main: `${title("choose.title")}<p class="lead">${t("choose.lead")}</p>
    <div class="opts" role="radiogroup" aria-label="${t("choose.title")}">${SYMPTOMS.map(([name, code]) =>
      `<label class="opt">${icon(code)}<span><b>${t(`symptom.${name}`)}</b><small>${t(`symptom.${name}_text`)}</small></span><input type="radio" name="symptom" value="${name}"${S.symptom === name ? " checked" : ""}></label>`).join("")}</div>${modes()}
    <div class="start"><p><b>${S.symptom ? t("choose.time", { seconds: seconds() }) : t("choose.pick")}</b><span class="muted">${t("choose.safe")}</span></p>${button("begin", "choose.start", { main: true, disabled: !S.symptom })}</div>${S.message ? message() : ""}` }),

  permission: () => ({ step: 1, settings: true, main: `${back()}${title("permission.title")}<p class="lead">${t("permission.lead")}</p>
    <ul class="facts">${[["what", ICON.eye], ["ask", ICON.pc]].map(([k, c]) =>
      `<li>${icon(c)}<div><b>${t(`permission.${k}`)}</b><span class="muted">${t(`permission.${k}_text`)}</span></div></li>`).join("")}</ul>
    <p class="note">${t("permission.without_note")}</p><div class="acts">${button("allow", "permission.allow", { main: true })}${button("start", "permission.without")}</div>${message()}` }),

  scanning: () => {
    const p = S.progress;
    return { step: 2, main: `${title("scanning.title")}<p class="lead" role="status">${t(`doing.${p.current}`)}</p>
    ${progress(p)}
    <p class="note">${t("scanning.note")}</p><div class="acts">${button("cancel", "scanning.cancel")}</div>` };
  },

  done: () => {
    const { offline } = S.result;
    return { step: 3, settings: true, main: `${title(S.result.mode === "full" ? "done.title_full" : "done.title")}<p class="lead">${found(S.result)}</p>${who()}
    <p class="note">${t(offline ? "done.offline" : S.result.identity.hidden ? "done.note_hidden" : "done.note")}</p><div class="acts">${share(offline)}</div>${link("preview", "done.preview")}${programError()}${message()}` };
  },

  incomplete: () => ({ step: 3, settings: true, main: `${title("incomplete.title")}<p class="lead">${t("incomplete.count", { done: S.result.completed, total: S.result.total })}</p>${who()}
    <p class="note">${t("incomplete.note")}</p><div class="acts">${button("retry", "incomplete.retry", { icon: ICON.retry, main: true })}${button("email", "done.email", { icon: ICON.mail })}${button("save", "done.save", { icon: ICON.save })}</div>${link("preview", "done.preview")}${programError()}${message()}` }),

  preview: () => ({ step: 3, settings: true, top: true, main: `${back()}${title("report.title")}<p class="note" style="margin-top:6px">${t("report.lead")}</p>
    <section class="sheet" tabindex="0" aria-label="${t("report.title")}"><h2>${t(`symptom.${S.result.symptom}`)}</h2><p class="muted">${t(`mode.${S.result.mode}_scan`)}</p>${!S.result.complete ? `<p class="st warning">${t("incomplete.title")}. ${t("incomplete.count", { done: S.result.completed, total: S.result.total })}</p>` : ""}${who()}${S.result.problems.length ? `<p class="st warning">${t("report.problem", { codes: S.result.problems.map((p) => p.code).join(", ") })}</p>` : ""}
    <table><thead><tr><th>${t("report.check")}</th><th>${t("report.data")}</th><th>${t("report.result")}</th></tr></thead><tbody>${S.result.checks.map((c) =>
      `<tr><td>${t(`check.${c.name}`)}</td><td class="muted">${t(`data.${c.data}`, c.values)}</td><td><span class="st ${c.status}">${icon(ICON[c.status])}${t(`status.${c.status}`)}</span></td></tr>`).join("")}</tbody></table>
    ${S.result.details.length ? `<h2>${t("details.title")}</h2>${evidence()}` : ""}</section>
    ${hideNames()}<div class="acts fixed">${share(S.result.offline)}</div>${S.message ? message() : ""}` }),

  email: () => ({ step: 3, settings: true, main: `${title("email.title")}<p class="lead">${t("email.not_sent")}</p><p class="note">${t("email.note")}</p>
    ${steps([`<b>${t("email.attach")}</b><span class="muted">${t("email.attach_text")}</span>${box(S.saved.name, "folder", "email.folder")}`,
      `<b>${t("email.press")}</b><span class="muted">${t("email.press_text")}</span>`])}${link("fallback", "email.failed")}${S.message ? message() : ""}` }),

  fallback: () => ({ step: 3, settings: true, main: `${title("fallback.title")}<p class="lead">${t("fallback.lead")}</p>
    ${steps([`<b>${t("fallback.open")}</b><span class="muted">${t("fallback.open_text")}</span>${box(boot.email, "copy", "fallback.copy")}`,
      `<b>${t("fallback.attach")}</b>${box(S.saved.name, "folder", "email.folder")}`,
      `<b>${t("fallback.press")}</b><span class="muted">${t("email.not_sent")}</span>`])}${S.message ? message() : ""}` }),

  settings: () => ({ top: true, main: `${back()}${title("settings.title")}<div class="group">${language()}</div>
    ${about()}${S.message ? message() : ""}` }),

  problem: () => ({ step: 3, settings: true, top: true, main: problemView() }),
};

const CLIENT_ACTIONS = {
  retry: start,
  /* Some checks of the Full mode need the permission, so it is explained first. */
  begin: async () => { if (S.mode === "full" && !boot.admin) { S.back = S.screen; go("permission"); } else await start(); },
  /* When Windows says yes, this window closes by itself. */
  allow: async () => { if (!await api.ask_permission(S.symptom)) say(plain("permission.declined"), true); },
  cancel: stopScan,
  email: async () => { const r = await api.send_email(); if (saved(r)) go(r.opened ? "email" : "fallback"); },
  copy: () => copy(boot.email, "fallback.copied"),
  preview: () => { S.back = S.screen; go("preview"); },
  settings: () => { S.backSettings = S.screen; go("settings"); },
  fallback: () => go("fallback"),
  back: () => go(S.screen === "settings" ? S.backSettings : S.screen === "faults" ? S.backFaults : S.back),
};

/* Under the brand: the steps and Settings. */
const frame = (view) => {
  const steps = ["choose", "check", "done"].map((name, k) => {
    const n = k + 1;
    return n < view.step ? `<li><span>${icon(ICON.check)}</span>${t(`step.${name}`)}</li>` : `<li${n === view.step ? ' aria-current="step"' : ""}><span>${n}</span>${t(`step.${name}`)}</li>`;
  }).join("");
  const aside = `${view.step ? `<ol class="steps">${steps}</ol>` : ""}${view.aside || ""}${view.settings ? `<div class="foot"><button data-do="settings">${t("settings.title")}</button></div>` : ""}`;
  return wide({ ...view, aside });
};

launch({
  home: () => {
    if (boot.chosen.symptom) { S.symptom = boot.chosen.symptom; S.mode = boot.chosen.mode; boot.chosen = {}; }
    go("choose");
  },
  frame,
  finished: () => go(S.result.complete ? "done" : "incomplete"),
  screens: CLIENT_SCREENS,
  actions: CLIENT_ACTIONS,
  changes: { mode: (field) => { S.mode = field.value; draw(false); } },
});
