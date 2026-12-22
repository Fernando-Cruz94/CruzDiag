"""The real windows, with real clicks. ``window_walk.py`` visits the screens."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from cruzdiag import app

SCREENS = {
    "client": {
        "first",
        "choose",
        "settings",
        "scanning",
        "done",
        "offline",
        "problem",
        "preview",
        "email",
        "fallback",
        "incomplete",
        "failure",
    },
    "tech": {
        "first",
        "home_empty",
        "home",
        "home_pc",
        "home_last",
        "home_gone",
        "opened",
        "scan",
        "symptom",
        "full",
        "device",
        "reports",
        "settings",
        "failure",
    },
}


@pytest.fixture(scope="module", params=SCREENS)
def walk(request, tmp_path_factory) -> dict:
    folder = tmp_path_factory.mktemp("window")
    script = Path(__file__).with_name("window_walk.py")
    done = subprocess.run(
        [sys.executable, str(script), str(folder), request.param],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert done.returncode == 0, done.stderr
    answer = json.loads((folder / "walk.json").read_text("utf-8"))
    if answer["engine"] != "edgechromium":
        pytest.skip("This PC has no WebView2")
    return answer | {"edition": request.param}


def views(walk, *names) -> list[dict]:
    return [view for view in walk["seen"] if view["name"] in names]


def test_every_screen_opens_in_both_languages(walk):
    assert not walk["error"]
    for language in ("en", "es"):
        seen = {v["name"] for v in walk["seen"] if v["language"] == language}
        assert seen == SCREENS[walk["edition"]]


def test_no_text_is_cut_in_the_smallest_window(walk):
    assert not [(v["name"], v["language"], v["cut"]) for v in walk["seen"] if v["cut"]]


def test_no_text_is_left_unfilled(walk):
    for view in walk["seen"]:
        assert not re.search(r"undefined|null|NaN|{\w+}", view["text"]), view["name"]


def test_keyboard_starts_at_the_title_of_each_screen(walk):
    # Without leaving the screen, the focus stays where it was.
    same = [("first", "es"), ("home_gone", "en"), ("home_gone", "es")]
    moved = [v for v in walk["seen"] if (v["name"], v["language"]) not in same]
    assert {v["focus"] for v in moved if v["name"] != "opened"} == {"H1"}


def test_technician_window_has_both_themes_with_the_same_structure(walk):
    if walk["edition"] != "tech":
        pytest.skip("The client has only the dark theme")
    for name in SCREENS["tech"] - {"first", "home_empty"}:
        for language in ("en", "es"):
            dark, light = (
                next(v for v in views(walk, name) if (v["theme"], v["language"]) == (t, language))
                for t in ("dark", "light")
            )
            assert dark["background"] != light["background"]
            # Tag, position and size. Only the colors change.
            assert [e[:5] for e in dark["layout"]] == [e[:5] for e in light["layout"]], name


def test_technician_home_hides_the_name_and_opens_the_report(walk):
    if walk["edition"] != "tech":
        pytest.skip("Only the technician has Home")
    for view in views(walk, "home_pc"):
        hidden = "[hidden]" if view["language"] == "en" else "[oculto]"
        assert hidden in view["text"] and "Workstations" in view["text"]
    assert walk["opened"] and all(path.endswith("CruzDiag-report.html") for path in walk["opened"])


def test_window_starts_with_the_color_of_its_theme():
    assert app.background("dark") != app.background("light")
