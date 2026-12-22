"""Opens a real window, hidden, and visits every screen in both languages.

It receives a folder and the edition: "client" or "tech".

``test_window.py`` runs it as a separate program, because a window needs the main thread. The
scans are invented and nothing is opened, sent or saved outside the folder it receives.
"""

import json
import sys
import threading
import time
from pathlib import Path

import webview

from cruzdiag import app, last_report, scan
from cruzdiag.model import Check, Step

# Size of the smallest window where every screen must fit (AC-0.5).
SIZE = {"width": 1040, "height": 680, "hidden": True}
gate = threading.Event()  # Closed while a screen with a running scan is being read.

SNAPSHOT = """(() => {
  const all = [...document.querySelectorAll("#app *")];
  const cut = (e) => getComputedStyle(e).display !== "inline" && e.scrollWidth > e.clientWidth + 1;
  return {
    screen: S.screen,
    title: document.querySelector("h1").textContent,
    text: document.getElementById("app").innerText,
    focus: document.activeElement.tagName,
    language: document.documentElement.lang,
    theme: document.documentElement.dataset.theme,
    background: getComputedStyle(document.body).backgroundColor,
    cut: all.filter(cut).map((e) => `${e.tagName}.${e.className}`),
    layout: all.map((e) => {
      const box = e.getBoundingClientRect(), style = getComputedStyle(e);
      return [e.tagName, box.x, box.y, box.width, box.height, style.color, style.fontSize];
    }),
  };
})()"""


def step(name: str, data: str, status: str, **values) -> Step:
    def run(context):
        gate.wait(20)
        return Check(name, data, status, values)

    return Step(name, run, 1, 30)


def broken(context):
    raise KeyError("invented")


scan.PLANS = {
    **scan.PLANS,
    "slow_pc": (
        step("memory", "memory_use", "warning", n=86, free=1, size=8),
        Step("processor", broken, 1, 30),
    ),
    "no_internet": (step("adapter", "not_connected", "critical"),),
}


class Walk:
    """Visits the client window."""

    home = "choose"

    def __init__(self, window: webview.Window) -> None:
        self.window, self.seen = window, []

    def js(self, code: str):
        return self.window.evaluate_js(code)

    def until(self, condition: str) -> None:
        end = time.monotonic() + 15
        while not self.js(condition):
            if time.monotonic() > end:
                raise TimeoutError(f"{condition}, on {self.js('S.screen')}")
            time.sleep(0.02)

    def click(self, selector: str) -> None:
        self.js(f"document.querySelector({json.dumps(selector)}).click()")

    def see(self, name: str, screen: str) -> None:
        self.until(f"S.screen === '{screen}'")
        self.seen.append({"name": name, **self.js(SNAPSHOT)})

    def press(self, action: str, screen: str, name: str = "") -> None:
        self.click(f"[data-do={action}]")
        self.see(name or screen, screen)

    def scan(self, symptom: str) -> None:
        gate.clear()
        self.js("go('choose')")
        self.click(f"[value={symptom}]")
        self.press("start", "scanning")

    def first_run(self) -> None:
        self.until("typeof S !== 'undefined' && S.screen === 'first'")
        self.see("first", "first")
        self.click("[value=es]")
        self.until("document.documentElement.lang === 'es'")
        self.see("first", "first")
        self.click("[value=en]")
        self.until("document.documentElement.lang === 'en'")
        self.click("[type=checkbox]")
        self.press("accept", self.home)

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
        self.press("email", "email")
        self.press("fallback", "fallback")
        self.scan("no_internet")
        self.press("cancel", "incomplete")
        self.scan("no_internet")
        gate.set()
        self.see("offline", "done")
        self.js("guard(async () => { throw new TypeError('invented'); })()")
        self.see("failure", "failure")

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

    def every_screen(self) -> None:
        self.press("home", "home", "home_empty")
        for name in ("scan", "device", "reports", "settings"):
            self.press(name, name)
        self.press("home", "home")
        self.until("S.pc && document.querySelectorAll('#pc dt').length === 5")
        self.see("home_pc", "home")
        self.click(".pick[value=low_disk]")
        self.see("symptom", "scan")
        self.press("home", "home")
        self.click(".pick[value=full]")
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

    def everything(self) -> None:
        self.first_run()
        for theme in ("light", "dark"):
            for language in ("es", "en"):
                self.press("settings", "settings")
                self.click(f"[value={language}]")
                self.until(f"document.documentElement.lang === '{language}'")
                self.click(f"[value={theme}]")
                self.until(f"document.documentElement.dataset.theme === '{theme}'")
                self.every_screen()


def remember(folder: Path, status: str) -> None:
    saved = folder / "CruzDiag-report.html"
    saved.write_text("invented", "utf-8")
    result = scan.ScanResult("slow_pc", 2)
    result.checks = [Check("memory", "memory_use", s, {}) for s in (status, "critical")]
    last_report.remember(result, saved, folder)


def tech_window(folder: Path) -> webview.Window:
    from cruzdiag import device, tech

    facts = [
        device.Fact(
            "device.system", "", {"name": "Microsoft Windows 11 Pro for Workstations 25H2"}
        ),
        device.Fact("check.memory", "data.memory_use", {"n": 40, "free": 75, "size": 128}, "ok"),
        device.Fact("check.windows_disk", "data.windows_no_answer", status="skipped"),
        device.Fact("device.restart", "", {"days": 123}),
    ]
    tech.device.read = lambda **options: device.Sheet(None, facts)
    return app.create_window(tech.TechApi(folder / "settings.json", folder / "reports"))


def client_window(folder: Path) -> webview.Window:
    return app.create_window(app.Api(folder / "settings.json", folder / "reports"))


def main(folder: Path, edition: str) -> None:
    opened: list[str] = []
    app.os.startfile = lambda target: opened.append(str(target))
    app.subprocess.Popen = lambda command: opened.append(" ".join(command))
    create = webview.create_window
    webview.create_window = lambda *args, **options: create(*args, **{**options, **SIZE})
    technician = edition == "tech"
    window = tech_window(folder) if technician else client_window(folder)
    walk, error = (TechWalk if technician else Walk)(window), []
    walk.folder = folder

    def visit() -> None:
        try:
            window.events.loaded.wait(20)
            walk.everything()
        except Exception as failure:
            error.append(f"{type(failure).__name__}: {failure}")
        finally:
            gate.set()
            window.destroy()

    webview.start(visit)
    answer = {
        "engine": webview.renderer,
        "error": "".join(error),
        "opened": opened,
        "seen": walk.seen,
    }
    (folder / "walk.json").write_text(json.dumps(answer), encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2])
