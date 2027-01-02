"""Opens a real window, hidden, and visits every screen in both languages.

It receives a folder, the edition ("client" or "tech") and the theme that the technician chooses.

``test_window.py`` runs it as a separate program, because a window needs the main thread. The
scans are invented and nothing is opened, sent or saved outside the folder it receives.
"""

import functools
import json
import os
import sys
import threading
import time
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import psutil
import webview

from cruzdiag import app, i18n, identity, last_report, report, scan
from cruzdiag.model import Check, Step
from cruzdiag.solutions import changes, journal
from fake_windows import FakeWindows

# Size of the smallest window where every screen must fit (AC-0.5).
SIZE = {"width": 1040, "height": 680, "hidden": True}
SLOW = float(os.environ.get("CRUZDIAG_SLOW") or 0)  # Seconds. See ``be_slow``.
gate = threading.Event()  # Closed while a screen with a running scan is being read.
reading = threading.Event()  # Closed while the device sheet is being read.
asking = threading.Event()  # Closed while the other DNS servers have not answered.

INVENTED = "INVENTED-PERSONAL-DATA-0123456789"
WHO = identity.Identity("FAMILY-LAPTOP-IN-THE-LIVING-ROOM", "José", "Maker Laptop 5")
SITE = "https://intranet.a-very-long-name-for-a-company.example.com/start"

SNAPSHOT = """(() => {
  const all = [...document.querySelectorAll("#app *")];
  // The text of a field moves with the cursor, so it is never lost.
  const cut = (e) => e.tagName !== "INPUT" && getComputedStyle(e).display !== "inline"
    && e.scrollWidth > e.clientWidth + 1;
  return {
    screen: S.screen,
    title: document.querySelector("h1").textContent,
    text: document.getElementById("app").innerText,
    page: document.querySelector("iframe")?.srcdoc || "",
    focus: document.activeElement.tagName,
    chosen: document.activeElement.dataset.do || "",
    language: document.documentElement.lang,
    theme: document.documentElement.dataset.theme,
    background: getComputedStyle(document.body).backgroundColor,
    fonts: [...document.fonts].map((font) => font.status),
    cut: all.filter(cut).map((e) => `${e.tagName}.${e.className}`),
    layout: all.map((e) => {
      const box = e.getBoundingClientRect(), style = getComputedStyle(e);
      return [e.tagName, box.x, box.y, box.width, box.height, style.color, style.fontSize];
    }),
  };
})()"""


# Some PCs take the focus from a button as soon as it is disabled, and others some time later. The
# tour does the first, so a button that is disabled while it works is seen on every PC.
STRICT = """(() => {
  const kind = HTMLButtonElement.prototype;
  const real = Object.getOwnPropertyDescriptor(kind, "disabled");
  Object.defineProperty(kind, "disabled", { ...real, set(on) {
    if (on && document.activeElement === this) this.blur();
    real.set.call(this, on);
  } });
})()"""
# Counts what the window asked the program and has not been answered. The one that asked goes on
# before it is discounted, so if that asks for something else, it never looks as if all was done.
COUNT = """(() => {
  window.pending = {};
  for (const [name, call] of Object.entries(api)) {
    if (typeof call !== "function") continue;
    api[name] = async (...values) => {
      pending[name] = (pending[name] || 0) + 1;
      try { return await call(...values); } finally { setTimeout(() => { pending[name] -= 1; }); }
    };
  }
})()"""


def step(name: str, data: str, status: str, **values) -> Step:
    def run(context):
        gate.wait(20)
        return Check(name, data, status, values)

    return Step(name, run, 1, 30)


def step_now(name: str, data: str, status: str, **values) -> Step:
    return Step(name, lambda context: Check(name, data, status, values), 1, 30)


def broken(context):
    raise KeyError("invented")


def memory(context):
    gate.wait(20)
    context.facts["closings"] = {"programs": [("an-app.exe", 4)], "days": 7}
    return Check("memory", "memory_use", "warning", {"n": 86, "free": 1, "size": 8})


scan.PLANS = {
    **scan.PLANS,
    "slow_pc": (
        Step("memory", memory, 1, 30),
        Step("processor", broken, 1, 30),
    ),
    "no_internet": (step("adapter", "not_connected", "critical"),),
}


# Invented results of the full diagnosis. The first ones do not wait, so they are done while
# the screen of the running scan is read.
WAIT_FROM = 3
RESULTS = {
    "windows_disk": ("drive_free", "critical", {"drive": "C", "free": 4, "size": 953, "n": 1}),
    "disk_type": ("windows_no_answer", "skipped", {}),
    "startup": ("startup_apps", "ok", {"n": 12}),
    "memory": ("memory_use", "warning", {"n": 86, "free": 1, "size": 8}),
    "processor": ("cpu_use", "ok", {"n": 12, "seconds": 10}),
    "pending_restart": ("restart_pending", "warning", {}),
    "closings": ("closings_found", "warning", {"n": 9, "most": 5, "days": 7}),
    "other_disks": (
        "drives_free",
        "warning",
        {"low": 1, "total": 3, "drive": "D", "free": 40, "size": 953, "n": 4},
    ),
    "temporary": ("temporary_gb", "ok", {"n": 14}),
    "space": (
        "space_found",
        "ok",
        dict(free=12, free_tenth=5, lose=101, lose_tenth=0, keep=33, keep_tenth=9),
    ),
    "installed": ("installed_found", "ok", {"antivirus": 1, "optimizers": 0, "maker": 3}),
    "windows_settings": ("settings_fine", "ok", {"n": 8}),
    "audio": ("audio_running", "ok", {}),
    "audio_output": ("output_headphones", "ok", {"outputs": 12, "microphones": 10}),
    "audio_volume": ("volume_muted", "warning", {"n": 100}),
    "adapter": ("wifi_connected", "ok", {}),
    "local_ip": ("assigned", "ok", {}),
    "router": ("replies", "warning", {"n": 0, "total": 4}),
    "internet_ip": ("ping_blocked", "ok", {}),
    "dns": ("names_found", "critical", {"n": 0, "total": 2}),
    "web": ("pages_opened", "ok", {"n": 2, "total": 2}),
}


def invented(real: Step, position: int) -> Step:
    data, status, values = RESULTS[real.name]

    def run(context):
        if position >= WAIT_FROM:
            context.tell(0.5)  # The page shows it without being drawn again.
            while not gate.wait(0.02) and not context.cancel.is_set():
                pass
        return Check(real.name, data, status, values)

    return replace(real, run=run)


class Walk:
    """Visits the client window."""

    home = "choose"

    def __init__(self, window: webview.Window) -> None:
        self.window, self.seen, self.facts, self.results = window, [], [], []
        self.pages, self.saved, self.levels_seen, self.copied = [], [], [], []
        self.searched: list[dict] = []

    def js(self, code: str):
        return self.window.evaluate_js(code)

    def until(self, condition: str) -> None:
        end = time.monotonic() + 15
        while not self.js(condition):
            if time.monotonic() > end:
                raise TimeoutError(f"{condition}, on {self.js('S.screen')}")
            time.sleep(0.02)

    def settle(self) -> None:
        """Wait until the window has every answer, except the ones that are held on purpose.

        Without this, what is read depends on how fast the PC is: it passes here and fails on
        GitHub, which is slower.
        """
        held = [] if asking.is_set() else ["explain"]
        held += [] if reading.is_set() else ["device_sheet"]
        waiting = (
            f"Object.keys(pending).filter((n) => pending[n] && !{json.dumps(held)}.includes(n))"
        )
        try:
            self.until(f"{waiting}.length === 0")
        except TimeoutError as error:
            raise TimeoutError(f"{error}, waiting for {self.js(waiting)}") from error

    def click(self, selector: str) -> None:
        self.settle()
        self.js(f"document.querySelector({json.dumps(selector)}).click()")
        self.settle()

    def see(self, name: str, screen: str) -> None:
        self.until(f"S.screen === '{screen}'")
        self.settle()
        self.seen.append({"name": name, **self.js(SNAPSHOT)})

    def press(self, action: str, screen: str, name: str = "") -> None:
        self.click(f"[data-do={action}]")
        self.see(name or screen, screen)

    def scan(self, symptom: str) -> None:
        gate.clear()
        self.js("go('choose')")
        self.click(f"[value={symptom}]")
        self.press("begin", "scanning")

    def first_run(self) -> None:
        self.until("typeof S !== 'undefined' && S.screen === 'first'")
        self.js(COUNT)
        self.js(STRICT)
        self.see("first", "first")
        self.click("[value=es]")
        self.until("document.documentElement.lang === 'es'")
        self.see("first", "first")
        self.click("[value=en]")
        self.until("document.documentElement.lang === 'en'")
        self.click("[type=checkbox]")
        self.press("accept", self.home)

    def names(self, screen: str) -> None:
        """Hides the names and shows them again."""
        self.click("[name=names]")
        self.until("S.result.identity.hidden && document.querySelector('[name=names]').checked")
        self.see("no_names", screen)
        if screen == "preview":
            self.press("back", "done", "done_hidden")
            self.click("[data-do=preview]")
            self.until("S.screen === 'preview'")
        self.click("[name=names]")
        self.until("!S.result.identity.hidden && !document.querySelector('[name=names]').checked")

    def full_mode(self) -> None:
        """The permission is explained, Windows says no, and the scan goes on without it."""
        gate.clear()
        self.js("go('choose')")
        self.click("[value=full]")
        self.until("S.mode === 'full' && document.querySelector('[value=full]').checked")
        self.see("choose_full", "choose")
        self.press("begin", "permission")
        self.click("[data-do=allow]")
        self.until("document.querySelector('.msg').textContent !== ''")
        self.see("declined", "permission")
        self.press("start", "scanning")
        gate.set()
        self.see("done_full", "done")
        self.js("go('choose')")
        self.click("[value=quick]")
        self.until("S.mode === 'quick'")

    def every_screen(self) -> None:
        self.js("go('choose')")
        self.press("settings", "settings")
        self.press("back", "choose")
        self.scan("slow_pc")
        gate.set()
        self.see("done", "done")
        self.press("problem", "problem")
        self.press("back", "done")
        self.press("preview", "preview")
        self.names("preview")
        self.press("email", "email")
        self.press("fallback", "fallback")
        self.full_mode()
        self.scan("no_internet")
        self.press("cancel", "incomplete")
        self.scan("no_internet")
        gate.set()
        self.see("offline", "done")
        self.js("guard(async () => { throw new TypeError('invented'); })()")
        self.see("failure", "failure")
        self.js("go('settings')")
        self.faults()
        self.press("back", "settings")

    def faults(self) -> None:
        """With the dates apart, two errors of the same second do not change places."""
        for n, path in enumerate(sorted(self.api._crashes.folder.glob("crash-*.json"))):
            data = json.loads(path.read_text("utf-8"))
            data["first"] = data["last"] = f"2026-01-02 03:0{n}:00"
            path.write_text(json.dumps(data), "utf-8")
        self.press("faults", "faults")

    def everything(self) -> None:
        self.first_run()
        self.every_screen()
        self.js("go('settings')")
        self.click("[value=es]")
        self.until("document.documentElement.lang === 'es'")
        self.every_screen()


class TechWalk(Walk):
    """Visits the technician window, also in both themes."""

    home = "home"

    def press(self, action: str, screen: str, name: str = "") -> None:
        if action == "scan" and self.js("S.screen") == "scan":
            action = "diagnosis"  # There the button starts the scan instead.
            self.js("S.result = null")
        super().press(action, screen, name)

    def every_screen(self) -> None:
        self.js("S.result = S.found = S.fixes = null")
        self.press("home", "home", "home_empty")
        self.searches()
        self.press("scan", "scan")
        self.sheet()
        self.press("reports", "reports", "reports_empty")
        self.options()
        self.choices()
        self.levels()
        self.advanced_sheet()
        self.scans()
        self.press("home", "home")
        self.until("S.pc && document.querySelectorAll('#pc dt').length === 6")
        self.see("home_pc", "home")
        # Half of a category was checked, and what was checked is fine.
        self.js(
            "window.kept = S.progress; S.progress = { ...kept, steps: ['memory', 'processor'],"
            " checks: [{ name: 'memory', status: 'ok' }] }; draw(false)"
        )
        self.see("home_half", "home")
        self.js("S.progress = kept; draw(false)")
        self.click("[data-do=openCategory]")
        self.until("S.screen === 'results' && S.tab !== 'important'")
        self.js("S.result = null")
        self.press("home", "home")
        self.click("[data-do=pick][value=low_disk]")
        self.see("symptom", "scan")
        self.press("home", "home")
        self.click("[data-do=pick][value=full]")
        self.see("full", "scan")
        remember(self.folder, "warning")
        self.press("home", "home", "home_last")
        self.press("openLast", "home", "opened")
        next(self.folder.glob("*.html")).unlink()
        self.click("[data-do=openLast]")
        self.until("document.querySelector('.msg').textContent !== ''")
        self.see("home_gone", "home")
        self.js("guard(async () => { throw new TypeError('invented'); })()")
        self.see("failure", "failure")
        self.press("home", "home")
        # Outside a button there is no guard: the window itself has to see it.
        self.js("setTimeout(() => { null.stray; }, 0)")
        self.see("stray", "failure")
        self.press("home", "home")
        self.press("settings", "settings")
        self.faults()
        self.press("back", "settings")
        self.press("home", "home")

    def picked(self) -> list[str]:
        return self.js("S.home.modules.map((m) => m.name).filter((name) => S.picks.has(name))")

    def tab(self, name: str) -> None:
        """A category, and it says which lines it has."""
        self.click(f"[role=tab][value={name}]")
        self.until(f"document.querySelector('[aria-selected=true]').value === '{name}'")

    def key(self, key: str, **more) -> None:
        options = json.dumps({"key": key, "bubbles": True, "cancelable": True, **more})
        self.settle()
        self.js(f"document.activeElement.dispatchEvent(new KeyboardEvent('keydown', {options}))")
        self.settle()

    def hits(self) -> list[str]:
        return self.js("[...document.querySelectorAll('#hits button')].map((e) => e.value)")

    def searches(self) -> None:
        """Ctrl+K, a word that people use, nothing, and what each kind of answer opens."""
        self.key("k", ctrlKey=True)
        found = {"focus": self.js("document.activeElement.name")}
        spanish = self.js("boot.language") == "es"
        for name, word in (
            ("internet", "internet"),
            ("sound", "sonido" if spanish else "sound"),
            ("disk", "DÍSCO" if spanish else "DÍSK"),
        ):
            self.find(word)
            found[name] = self.hits()
        self.find("internet")
        self.see("search", "home")
        self.key("Escape")
        found["closed"] = self.js("document.getElementById('hits').hidden && !S.query")
        self.find("xyz <b>")
        self.see("no_match", "home")
        self.find("bitlocker")
        self.key("Enter")
        self.see("search_check", "scan")
        found["off"] = [self.js("S.scanTab"), self.picked()]
        self.find("bitlocker")
        self.find("dns")
        self.key("Enter")
        found["check"] = [self.js("document.activeElement.value"), self.picked()]
        self.find("límites" if spanish else "limits")
        self.click("#hits [value='option:tests']")
        self.see("search_option", "settings")
        self.press("home", "home", "home_empty")
        self.searched.append(found)

    def find(self, text: str) -> None:
        self.js(
            f"(() => {{ const e = document.querySelector('[name=find]'); e.focus();"
            f" e.value = {json.dumps(text)};"
            " e.dispatchEvent(new Event('input', { bubbles: true })); })()"
        )

    def choices(self) -> None:
        """Symptom and by hand. What happened is written for the test."""
        self.press("scan", "scan")
        facts = {"empty": self.js("document.querySelector('[data-do=start]').disabled")}
        self.click("[name=symptom][value=full]")
        facts["symptom"] = self.picked()
        self.tab("net")
        self.click("[value=router]")
        facts["without_router"] = self.picked()
        self.click("[value=dns]")
        self.tab("perf")
        self.click("[value=memory]")
        facts["by_hand"] = self.picked()
        self.see("by_hand", "scan")
        facts["lines"] = []
        for name in self.js("S.home.categories"):
            self.tab(name)
            facts["lines"].append(self.js("document.querySelectorAll('[name=module]').length"))
        self.tab("symptoms")
        facts["radios"] = self.js("document.querySelectorAll('[name=symptom]:checked').length")
        self.facts.append(facts)

    def levels(self) -> None:
        """Advanced without the permission, and back to Basic."""
        self.press("diagnosis", "scan")
        self.click("[name=symptom][value=full]")
        self.click("[name=level][value=advanced]")
        self.until("S.home.level === 'advanced' && S.picks.has('disk_health')")
        facts = {"advanced": self.picked()}
        self.see("advanced", "scan")
        self.click("[name=mode][value=full]")
        self.until("S.home.mode === 'full' && S.picks.has('battery') && S.picks.has('drivers')")
        self.see("full_mode", "scan")
        self.click("[name=mode][value=deep]")
        self.until("S.home.mode === 'deep' && S.picks.has('disk_read')")
        self.tab("disk")
        self.see("deep_mode", "scan")
        self.click("[name=mode][value=quick]")
        self.until("S.home.mode === 'quick' && !S.picks.has('battery')")
        self.click("[data-do=restartAsAdmin]")
        self.message()
        self.see("declined", "scan")
        self.tab("perf")
        self.click("[value=memory]")
        self.click("[name=level][value=basic]")
        self.until("S.home.level === 'basic'")
        facts["basic"] = self.picked()
        self.tab("disk")
        facts["off"] = self.js("document.querySelector('[value=disk_health]').disabled")
        self.levels_seen.append(facts)

    def scan_full(self) -> None:
        # The page fills the zeros of a date the same way as Python.
        self.until(
            "plain('data.bios_date', { year: 2025, month: 4, day: 9 }).endsWith(' 2025-04-09')"
        )
        gate.clear()
        asking.clear()
        self.press("scan", "scan")
        self.click("[name=symptom][value=full]")
        self.click("[data-do=start]")
        self.until(f"S.screen === 'scanning' && S.progress.checks.length === {WAIT_FROM}")

    def explained(self, name: str) -> None:
        self.until("S.screen === 'results' && Boolean(S.found)")
        self.see(name, "results")

    def copy_and_open(self) -> None:
        """Every line of every tab, and the command of one of the problems."""
        self.js(
            "Object.defineProperty(navigator, 'clipboard', { configurable: true,"
            " value: { writeText: async (text) => { window.copied = text; } } })"
        )
        facts = {"items": {}, "texts": "", "main": self.js("S.found.causes[0].check")}
        facts["tabs"] = self.js("[...document.querySelectorAll('[role=tab]')].map((e) => e.value)")
        for tab in facts["tabs"]:
            self.tab(tab)
            facts["items"][tab] = self.js(
                "[...document.querySelectorAll('[data-do=item]')].map((e) => e.value)"
            )
            for item in facts["items"][tab]:
                self.click(f"[data-do=item][value='{item}']")
                closed = "document.querySelectorAll('details:not([open]) summary')"
                self.js(f"{closed}.forEach((e) => e.click())")
                facts["texts"] += self.js("document.querySelector('.detail').innerText") + "\n"
                if item in ("check:startup", "check:closings", "log"):
                    self.until("[...document.querySelectorAll('details')].every((e) => e.open)")
                    self.see(f"item_{item.split(':')[-1]}", "results")
        self.tab("important")
        self.click("[data-do=item][value='cause:dns_this_pc']")
        self.click(".detail [data-do=copyCommand]")
        self.until("Boolean(window.copied)")
        facts["copied"] = self.js("window.copied")
        facts["button"] = self.js("document.querySelector('.detail .box span').innerText")
        self.js("window.copied = ''")
        self.see("other_problem", "results")
        # The arrows go through the tabs and the lines.
        self.js("document.querySelector('[role=tab][value=important]').focus()")
        self.key("ArrowRight")
        facts["arrow"] = self.js("[S.tab, document.activeElement.value]")
        # Twice at once: the second one does nothing while the answer of the first one arrives.
        self.js(
            "(async () => { let n = 0, free; const held = new Promise((done) => { free = done; });"
            " edition.actions.twice = async () => { n += 1; await held; };"
            " const button = document.activeElement, real = button.dataset.do;"
            " button.dataset.do = 'twice'; button.click(); button.click();"
            " const kept = document.activeElement === button; free();"
            " await new Promise((next) => setTimeout(next)); button.click();"
            " button.dataset.do = real; window.twice = [n, kept]; })()"
        )
        self.until("Boolean(window.twice)")
        facts["twice"] = self.js("window.twice")
        self.tab("important")
        self.results.append(facts)

    def scans(self) -> None:
        self.scan_full()
        self.see("scanning", "scanning")
        self.press("cancel", "scanning", "confirm")
        self.press("keep", "scanning", "kept")
        self.click("[data-do=cancel]")
        self.click("[data-do=stop]")
        self.explained("incomplete")
        self.scan_full()
        gate.set()
        self.see("looking", "results")
        asking.set()
        self.explained("results")
        self.copy_and_open()
        self.solve()
        for name, symptom in (("own_site", "no_internet"), ("clean", "low_disk")):
            self.press("scan", "scan")
            self.click(f"[value={symptom}]")
            self.click("[data-do=start]")
            self.explained(name)
        self.api.set_mode("full")
        self.press("home", "home", "home")
        self.press("scan", "scan")
        self.click("[value=low_disk]")
        self.click("[data-do=start]")
        self.explained("full_results")
        self.click("[data-do=item][value=care]")
        self.see("care", "results")
        self.api.set_mode("quick")
        self.press("home", "home", "home")
        self.press("scan", "scan")
        self.click("[value=slow_pc]")
        self.click("[data-do=start]")
        self.explained("check_failed")
        self.press("problem", "problem")
        self.press("back", "results", "back")
        self.report()

    def phase(self, phase: str, name: str = "") -> None:
        self.until(f"S.solve.phase === '{phase}'")
        self.see(name or f"solve_{phase}", "solve")

    def confirm(self, name: str) -> None:
        self.click("[data-do=askSolve]")
        self.phase("ask", "solve_ask")
        self.click("[data-do=applySolution]")
        self.phase("done", name)

    def fix(self, key: str) -> None:
        self.click(f"[data-do=item][value='cause:{key}']")
        self.click(f".detail [data-do=solve][value={key}]")

    def solve(self) -> None:
        """From a problem to its solution, the undo, the practice and one that was cut."""
        self.fake.break_audio_volume()
        self.fake.break_startup()
        done = len(self.fake.done)
        self.fix("audio_volume")
        self.phase("preview")
        self.click("[data-do=askSolve]")
        self.click("[data-do=notYet]")
        self.phase("preview", "solve_not_yet")
        assert len(self.fake.done) == done
        self.confirm("solve_solved")
        self.press("results", "results", "solve_results")
        self.press("fixes", "fixes")
        self.click("[data-do=fixTab][value=history]")
        self.see("history", "history")
        self.click("[data-do=undoSolution]")
        self.phase("preview", "undo_preview")
        self.confirm("undo_done")
        assert len(self.fake.done) == done + 4
        self.press("history", "history", "history_undone")
        self.press("diagnosis", "results", "solve_undone")
        self.click("[data-do=item][value='check:startup']")
        self.see("solve_startup", "results")
        self.click("[data-do=solve][value=startup]")
        self.phase("choose")
        self.js(
            "[...document.querySelectorAll('[name=program]')].slice(0, 2).forEach((e) => e.click())"
        )
        self.click("[data-do=lookPrograms]")
        self.phase("preview", "solve_admin")
        self.click("[data-do=leaveSolve]")
        self.phase("choose", "solve_choose_again")
        self.press("leaveSolve", "results", "solve_left")
        self.api.set_solutions("practice")
        self.fix("audio_volume")
        self.phase("preview", "solve_practice")
        self.confirm("solve_practised")
        self.api.set_solutions("on")
        self.fake.volume = {"percent": 40, "muted": False}
        self.press("results", "results", "solve_results_again")
        self.fix("audio_volume")
        self.phase("done", "solve_not_now")
        assert len(self.fake.done) == done + 4
        self.fake.break_audio_volume()
        self.fake.refuses = {"set_volume"}
        self.press("results", "results", "solve_results_more")
        self.fix("audio_volume")
        self.phase("preview", "solve_preview_more")
        self.confirm("solve_failed")
        self.fake.refuses = set()
        self.click("[data-do=undoSolution]")
        self.phase("preview", "undo_failed")
        self.confirm("undo_failed_done")
        self.fake.break_windows_disk()
        self.press("home", "home", "home_results")
        self.click("[data-do=clean]")
        self.phase("choose", "clean_choose")
        self.click("#tree [value=recycle_bin]")
        assert self.js("document.querySelector('[name=program][value=recycle_bin]').checked")
        self.tab("browsers")
        self.see("clean_browsers", "solve")
        self.tab("all")
        for name in self.js("S.solve.programs.map((p) => p.id)"):
            if name != "recycle_bin":
                self.click(f"[name=program][value={name}]")
        self.see("clean_chosen", "solve")
        self.click("[data-do=lookPrograms]")
        self.phase("preview", "clean_preview")
        self.click("[data-do=leaveSolve]")
        self.phase("choose", "clean_chosen")
        self.click("[data-do=lookPrograms]")
        self.phase("preview", "clean_preview")
        self.confirm("clean_done")
        self.until("S.pc === null")  # Home must not show the free space of before.
        self.press("home", "home")
        self.until("S.pc && document.querySelectorAll('#pc dt').length === 6")
        self.see("clean_left", "home")
        change = changes.Change("firewall", "Public", False, True, "Public")
        journal._alive = lambda owner: False
        self.api._engine.journal.start("firewall", [change])
        self.press("settings", "settings")  # From Home itself, it would see the old one.
        self.press("home", "home", "home_unfinished")
        self.click("[data-do=keepUnfinished]")
        self.until("S.home.unfinished.length === 0")
        self.press("settings", "settings")
        self.tab("solutions")
        self.click("[name=solutions][value=off]")
        self.until("!S.home.can_solve")
        self.press("clean", "cleanOff", "clean_off")
        self.press("home", "home", "home_off")
        self.press("fixes", "fixes", "fixes_off")
        self.click("[data-do=openSwitch]")
        self.until("S.screen === 'settings'")
        self.click("[name=solutions][value=on]")
        self.until("S.home.can_solve")

    def message(self) -> None:
        self.until("document.querySelector('.msg').textContent !== ''")

    def sheet(self) -> None:
        reading.clear()
        self.js("S.sheet = null")
        self.click("[data-do=device]")
        self.until("document.getElementById('doing')?.textContent.endsWith('…')")
        self.until("document.getElementById('doing').textContent.includes(':')")
        self.see("reading", "device")
        reading.set()
        self.until("Boolean(S.sheet)")
        self.see("device", "device")
        self.click("[data-do=showPersonal]")
        self.until("Boolean(S.personal)")
        self.see("personal", "device")
        self.press("home", "home", "left")
        self.press("device", "device", "hidden_again")

    def advanced_sheet(self) -> None:
        """The advanced part arrives below what the sheet already had."""
        self.click("[name=level][value=advanced]")
        self.until("S.home.level === 'advanced'")
        reading.clear()
        self.js("S.advanced = null")
        self.click("[data-do=device]")
        self.until("document.querySelectorAll('.facts-group tr').length === 3")
        self.see("reading_advanced", "device")
        reading.set()
        self.until("S.advanced.complete && !S.readingAdvanced")
        self.see("device_advanced", "device")
        self.press("scan", "scan", "advanced")
        self.click("[name=level][value=basic]")
        self.until("S.home.level === 'basic'")
        self.press("device", "device", "basic_again")
        self.press("scan", "scan")

    def report(self) -> None:
        """The preview, a folder where it cannot be saved, and another one."""
        self.press("reports", "reports")
        self.pages.append(self.js("document.querySelector('iframe').srcdoc"))
        self.names("reports")
        folder = self.api._folder
        blocked = self.folder / "blocked"
        blocked.touch()
        self.api._folder = blocked
        self.click("[data-do=save]")
        self.message()
        self.see("not_saved", "reports")
        self.api._folder = folder
        self.click("[data-do=chooseFolder]")
        self.until("!S.blocked")
        self.click("[data-do=save]")
        self.until("document.querySelector('.msg').textContent.includes('.html')")
        self.see("saved", "reports")
        self.press("results", "results", "results_again")
        self.documents()

    def document(self, kind: str, sign: str = "S.preview") -> None:
        self.click(f"[name=kind][value={kind}]")
        self.until(f"S.doc.kind === '{kind}' && S.preview !== before && Boolean({sign})")
        self.js("window.before = S.preview")

    def documents(self) -> None:
        """Each document of the scan, and a report that arrived."""
        self.press("reports", "reports")
        self.js("window.before = S.preview")
        self.document("technical")
        self.see("technical", "reports")
        self.click("[name=format][value=json]")
        self.until("S.preview !== before")
        self.see("json", "reports")
        self.js("window.before = S.preview")
        self.document("customer")
        self.js(
            "(() => { const e = document.querySelector('[name=case]'); e.value = 'CASE-7';"
            " e.dispatchEvent(new Event('change', { bubbles: true })); })()"
        )
        self.until("document.querySelector('iframe').srcdoc.includes('CASE-7')")
        self.see("customer", "reports")
        self.js("window.before = S.preview; window.copied = ''")
        self.click("[data-do=ticket]")
        self.until("Boolean(window.copied)")
        ticket = self.js("window.copied")
        self.document("ai")
        self.see("ai", "reports")
        self.js("window.copied = ''")
        self.click("[data-do=copyText]")
        self.until("Boolean(window.copied)")
        self.copied.append([ticket, self.js("window.copied"), self.js("S.result.case")])
        self.document("compare", "S.preview === ''")
        self.see("nothing_to_compare", "reports")
        self.click("[data-do=compareWith]")
        self.until("Boolean(S.preview)")
        self.see("compare", "reports")
        self.click("[data-do=openReport]")
        self.until("S.result.received && Boolean(S.found)")
        self.see("received", "results")
        self.press("reports", "reports", "received_report")
        self.files.reverse()
        self.click("[data-do=openReport]")
        self.message()
        self.see("not_a_report", "reports")
        self.files.reverse()
        self.press("settings", "settings")
        self.tab("files")
        self.click("[data-do=exportSettings]")
        self.message()
        self.see("moved", "settings")
        self.tab("general")
        self.click("[data-do=look]")
        self.until("Boolean(S.update) && !S.looking")
        self.see("updates", "settings")
        self.js("S.update = null")

    def write(self, key: str, n: int, text: str) -> None:
        self.js(
            f'(() => {{ const e = document.querySelector(\'[data-key="{key}"][data-n="{n}"]\');'
            f" e.focus(); e.value = {json.dumps(text)};"
            " e.dispatchEvent(new Event('change', { bubbles: true })); })()"
        )

    def options(self) -> None:
        self.press("settings", "settings")
        for name in ("solutions", "files", "tests"):
            self.tab(name)
            self.see(f"settings_{name}", "settings")
        for key, n, text in (
            ("memory", 0, "99"),
            ("disk_gb", 1, "x"),
            ("server.1", 1, "dns.example.com"),
            ("site.4", 4, "https://user:secret@a.test"),
        ):
            self.write(key, n, text)
            self.until(f"S.wrong.has('{key}')")
        self.see("invalid", "settings")
        self.press("home", "home", "left")
        self.press("settings", "settings", "still_invalid")
        kept = self.api.options()
        self.write("memory", 0, "80")
        self.write("disk_gb", 1, "10")
        self.write("server.1", 1, "9.9.9.9")
        self.write("site.4", 4, "")
        self.until("S.wrong.size === 0 && document.getElementById('kept').textContent !== ''")
        self.see("corrected", "settings")
        self.saved.append([kept, self.api.options()])
        self.press("askReset", "settings", "ask_reset")
        self.click("[data-do=resetTests]")
        self.until("!S.resetting")
        self.see("reset", "settings")
        self.api.set_sites([SITE])

    def everything(self) -> None:
        self.first_run()
        for language in ("es", "en"):
            self.press("settings", "settings")
            self.click(f"[value={language}]")
            self.until(f"document.documentElement.lang === '{language}'")
            self.click(f"[value={self.theme}]")
            self.until(f"document.documentElement.dataset.theme === '{self.theme}'")
            self.every_screen()


def remember(folder: Path, status: str) -> None:
    saved = folder / "CruzDiag-report.html"
    saved.write_text("invented", "utf-8")
    result = scan.ScanResult("slow_pc", 2)
    result.checks = [Check("memory", "memory_use", s, {}) for s in (status, "critical")]
    last_report.remember(result, saved, folder)


def arrived(folder: Path) -> Path:
    """The report of another PC."""
    result = scan.ScanResult("not_sure", 2, finished_at=datetime(2026, 1, 2, 3, 4), mode="full")
    result.steps = ("disk_health", "memory")
    result.checks = [
        Check("disk_health", "disk_failing", "critical", {"n": 1}),
        Check("memory", "memory_use", "ok", {"n": 40, "free": 5, "size": 8}),
    ]
    who = identity.Identity("OTHER-LAPTOP", "Invented", "Maker Laptop 6")
    page = report.render(result, i18n.load("en"), "en", who)
    path = folder / "arrived.htm"
    path.write_text(page, "utf-8")
    return path


def tech_window(folder: Path) -> webview.Window:
    from cruzdiag import compare, device, tech

    class Usage:
        def top(self):
            names = [(f"a-program-with-a-long-name-{n}.exe", 12.34 - n) for n in range(5)]
            return names, names

    def ask_servers(servers):
        asking.wait(20)
        return {server: n > 0 for n, server in enumerate(servers)}

    tech.processes.Usage = Usage
    failed = [(f"a-program-that-fails-{n}.exe", 5 - n) for n in range(5)]
    tech.closings.programs = lambda facts: failed
    tech.services.problems = lambda facts: [("Windows Update", "disabled"), ("DHCP", "stopped")]
    tech.devices.problems = lambda facts: [
        ("", 28, "VEN_10DE&DEV_2684"),
        ("A device with a very long name that does not fit in one line of the window", 43, ""),
    ]
    tech.events.unclassified = lambda facts: [
        ("Microsoft-Windows-Windows Firewall With Advanced Security (2042)", 1234)
    ]
    tech.firmware.bios = lambda facts: [("An invented BIOS maker with a long name", "F.42 Rev.A")]
    tech.installed.names = lambda facts: [("An invented optimizer with a long name", "optimizer")]
    tech.installed.recent = lambda facts: [("An invented program with a long name", 12)]
    sizes = {"space": {"places": [("old_windows", 103424), ("browsers", 700)]}}
    tech.details.places = lambda facts, real=tech.details.places: real(sizes)
    tech.startup.programs = lambda facts: [f"Invented program {n}" for n in range(12)]
    compare.ask_servers = ask_servers
    compare.open_sites = lambda sites: dict.fromkeys(sites, "no_name")
    scan.PLANS |= {
        "no_internet": (step("web", "pages_opened", "ok", n=2, total=2),),
        "low_disk": (step("temporary", "temporary_gb", "ok", n=2),),
    }

    names = [
        device.Fact("device.pc_name", "device.is", {"name": WHO.pc}),
        device.Fact("device.user", "device.is", {"name": WHO.user}),
    ]
    facts = [
        *names,
        device.Fact(
            "device.system", "", {"name": "Microsoft Windows 11 Pro for Workstations 25H2"}
        ),
        device.Fact("check.memory", "data.memory_use", {"n": 40, "free": 75, "size": 128}, "ok"),
        device.Fact("check.windows_disk", "data.windows_no_answer", status="skipped"),
        device.Fact("device.restart", "", {"days": 123}),
    ]
    tech.ADDED_FULL = {"low_disk": ("battery", "stability", "graphics")}
    history = {
        "battery": ("battery_health", "warning", {"n": 41}),
        "graphics": ("graphics_fine", "ok", {"n": 1, "months": 36}),
        "stability": (
            "stability_points",
            "warning",
            {"n": 3, "tenth": 2, "low": 1, "low_tenth": 0, "days": 30},
        ),
    }
    tech.HISTORY = tuple(
        replace(s, run=lambda context, s=s: Check(s.name, *history[s.name]))
        if s.name in history
        else s
        for s in tech.HISTORY
    )
    tech.FULL = tuple(invented(step, n) for n, step in enumerate(tech.FULL))
    sheet = [
        *names,
        *facts[3:5],
        device.Fact("device.system", "device.system_data", dict(name="W", build="1", bits="64")),
        device.Fact("device.computer", "device.is", {"name": "A maker with a very long name " * 5}),
        device.Fact("device.other_disk", "data.no_other_disks"),
        *[device.Fact("device.wifi", "device.disconnected", {"name": f"Wi-Fi {n}"}) for n in "123"],
        device.Fact("device.battery", "device.not_present"),
    ]
    personal = [device.Fact(name, "device.is", {"name": INVENTED}) for name in device.PERSONAL]

    def read(doing=lambda name: None, parts=None, **options):
        if options.get("personal"):
            return device.Sheet(None, personal)
        if parts is not None:
            return device.Sheet(None, facts)
        doing("check.windows_disk")
        reading.wait(20)
        return device.Sheet(datetime(2026, 1, 2, 3, 4), sheet)

    def slow(context):
        reading.wait(20)
        return Check("updates", "windows_no_answer", "skipped")

    off = {"off": 3, "total": 3}
    device.ADVANCED = (
        (
            "device.security",
            (
                step_now("disk_health", "needs_admin", "skipped"),
                step_now("firewall", "firewall_off", "warning", **off),
            ),
        ),
        ("device.windows", (Step("updates", slow, 5, 30),)),
    )
    tech.device.read = read
    tech.admin.is_admin = lambda: False
    tech.admin.open_again = lambda code: False
    tech.releases.look = lambda: ("new", "12.34.56")
    files = [arrived(folder), folder / "other.txt"]
    files[1].write_text("Something else", "utf-8")
    tech.ask_file = lambda start, kind: str(files[0])
    TechWalk.files = files
    tech.ask_folder = lambda start: str(folder / "chosen")
    api = tech.TechApi(folder / "settings.json", folder / "reports")
    api._settings.test_sites = [SITE]
    return app.create_window(api)


def client_window(folder: Path) -> webview.Window:
    app.admin.is_admin = lambda: False
    app.admin.open_again = lambda code, options: False
    app.full.EVERY = (
        step("memory", "memory_use", "warning", n=86, free=1, size=8),
        step("disk_health", "needs_admin", "skipped"),
    )
    return app.create_window(app.Api(folder / "settings.json", folder / "reports"))


def be_slow(api) -> None:
    """Like the machines of GitHub: two processors, and every answer of the program late.

    What the window shows before the answer arrives is then what a hurried test would see.
    """
    me = psutil.Process()
    me.cpu_affinity(me.cpu_affinity()[:2])  # The window starts later and inherits it.

    def late(work):
        @functools.wraps(work)
        def answer(*values):
            time.sleep(SLOW)
            return work(*values)

        return answer

    for name in dir(type(api)):
        if not name.startswith("_") and callable(getattr(api, name)):
            setattr(api, name, late(getattr(api, name)))


def main(folder: Path, edition: str, theme: str) -> None:
    opened: list[str] = []
    identity.read = lambda: WHO
    app.os.startfile = lambda target: opened.append(str(target))
    app.subprocess.Popen = lambda command: opened.append(" ".join(command))
    create = webview.create_window
    webview.create_window = lambda *args, **options: create(*args, **{**options, **SIZE})
    technician = edition == "tech"
    window = tech_window(folder) if technician else client_window(folder)
    walk, error = (TechWalk if technician else Walk)(window), []
    walk.folder, walk.theme, walk.api = folder, theme, window._js_api
    if SLOW:
        be_slow(walk.api)
    if technician:
        walk.fake = FakeWindows(setattr)  # After the window: only the solutions use it.

    def visit() -> None:
        try:
            window.events.loaded.wait(20)
            walk.everything()
        except Exception as failure:
            error.append(f"{type(failure).__name__}: {failure}")
        finally:
            gate.set()
            asking.set()
            reading.set()
            window.destroy()

    webview.start(visit)
    answer = {
        "engine": webview.renderer,
        "error": "".join(error),
        "opened": opened,
        "seen": walk.seen,
        "facts": walk.facts,
        "results": walk.results,
        "pages": walk.pages,
        "saved": walk.saved,
        "levels": walk.levels_seen,
        "copied": walk.copied,
        "searched": walk.searched,
    }
    (folder / "walk.json").write_text(json.dumps(answer), encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]), *sys.argv[2:])
