"""Opens the real client window, hidden, and visits every screen in both languages.

``test_window.py`` runs it as a separate program, because a window needs the main thread. The
scans are invented and nothing is opened, sent or saved outside the folder it receives.
"""

import json
import sys
import threading
import time
from pathlib import Path

import webview

from cruzdiag import app, scan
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
        self.press("accept", "choose")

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


def main(folder: Path) -> None:
    opened: list[str] = []
    app.os.startfile = lambda target: opened.append(str(target))
    app.subprocess.Popen = lambda command: opened.append(" ".join(command))
    create = webview.create_window
    webview.create_window = lambda *args, **options: create(*args, **{**options, **SIZE})
    window = app.create_window(app.Api(folder / "settings.json", folder / "reports"))
    walk, error = Walk(window), []

    def visit() -> None:
        try:
            window.events.loaded.wait(20)
            walk.first_run()
            walk.every_screen()
            walk.js("go('settings')")
            walk.click("[value=es]")
            walk.until("document.documentElement.lang === 'es'")
            walk.every_screen()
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
    main(Path(sys.argv[1]))
