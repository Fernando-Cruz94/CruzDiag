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

const symptomKey = (name) => (name === "full" ? "home.full_name" : `symptom.${name}`);
const bar = (key, action = "") => `<div class="top">${title(key)}${action}</div>`;
const line = (name, value) => `<dt>${name}</dt><dd>${value}</dd>`;
const badge = (status, text) => `<span class="badge ${status}">${icon(ICON[status])}${text}</span>`;

const symptomRow = ({ name, checks, seconds }) => {
  const text = `<b>${t(symptomKey(name))}</b><span class="muted">${t(`home.${name}`)}</span>`;
  return checks
    ? `<tr><td><button class="pick" data-do="pick" value="${name}">${text}</button></td><td class="num">${checks}</td><td class="num">${t("home.seconds", { n: seconds })}</td><td>${t("home.basic")}</td></tr>`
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

/* Screens of the next steps of v0.5. The terminal already does their work. */
const soon = (key, command) => ({ main: `${bar(key)}<div class="body"><p class="note">${t(command ? "home.soon" : "home.soon_full")}</p>${command ? box(command, "copyCommand", "failure.copy") : ""}${message()}</div>` });

const TECH_SCREENS = {
  home: () => ({ main: `${bar("home.title", button("scan", "home.menu_scan", { main: true }))}
    <div class="split"><div><table><thead><tr>${["symptom", "checks", "time", "level"].map((k) => `<th scope="col">${t(`home.${k}`)}</th>`).join("")}</tr></thead><tbody>${S.home.symptoms.map(symptomRow).join("")}</tbody></table>${message()}</div>
    <aside class="info"><section><h2>${t("home.last")}</h2>${lastReport(S.home.last)}</section>
    <section><h2>${t("home.this_pc")}</h2><div id="pc">${thisPc()}</div>${link("device", "home.open_device")}</section></aside></div>` }),

  scan: () => soon(S.symptom ? symptomKey(S.symptom) : "home.menu_scan", S.symptom === "full" ? "" : `cruzdiag-tech scan ${(S.symptom || "no_internet").replace("_", "-")}`),
  device: () => soon("home.menu_device", "cruzdiag-tech device"),
  reports: () => soon("home.menu_reports", "cruzdiag-tech scan --save"),

  settings: () => ({ main: `${bar("settings.title")}<div class="body"><div class="group">${language()}</div>
    <div class="group">${radios("theme", "tech.theme", { dark: t("tech.dark"), light: t("tech.light") }, boot.theme)}</div>${about()}${message()}</div>` }),
};

const readPc = guard(async () => {
  S.pc = await api.this_pc();
  if (S.screen === "home") document.getElementById("pc").innerHTML = thisPc();
});
const show = (screen) => () => { S.symptom = ""; go(screen); };

const TECH_ACTIONS = {
  scan: show("scan"),
  device: show("device"),
  reports: show("reports"),
  settings: show("settings"),
  pick: (target) => { S.symptom = target.value; go("scan"); },
  copyCommand: () => copy(root.querySelector(".box code").textContent, "failure.copied"),
  openLast: async () => {
    const r = await api.open_last();
    if (r.ok) return;
    S.home = await api.home(); // The file may have been deleted while Home was open.
    say(r.reason || plain("home.report_gone"), true);
  },
};

const TECH_CHANGES = {
  theme: async (field) => {
    boot.theme = document.documentElement.dataset.theme = field.value;
    const r = await api.set_theme(field.value);
    draw(false);
    if (!r.ok) say(plain("settings.not_saved", { reason: r.reason }), true);
  },
};

/* The first run and the failure notice look like the client's: nothing else to do there. */
const dense = (view) => `<div class="console"><div class="side">${brand()}<nav aria-label="${t("home.menu")}">${MENU.map(([name, code]) =>
  `<button data-do="${name}"${S.screen === name ? ' aria-current="page"' : ""}>${icon(code)}${t(`home.menu_${name}`)}</button>`).join("")}</nav>
  <footer>${t("home.level")}: ${t("home.basic")}<br>${esc(boot.languages[boot.language])}, v${esc(boot.version)}</footer></div><main>${view.main}</main></div>`;

launch({
  home: async () => { S.home = await api.home(); go("home"); if (!S.pc) readPc(); },
  frame: (view) => (S.screen === "first" || S.screen === "failure" ? `<div class="wide">${wide(view)}</div>` : dense(view)),
  screens: TECH_SCREENS,
  actions: TECH_ACTIONS,
  changes: TECH_CHANGES,
});
