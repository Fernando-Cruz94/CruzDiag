"""The real client window, with real clicks. ``window_walk.py`` visits the screens."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from cruzdiag import app

SCREENS = {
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
}


@pytest.fixture(scope="module")
def walk(tmp_path_factory) -> dict:
    folder = tmp_path_factory.mktemp("window")
    script = Path(__file__).with_name("window_walk.py")
    done = subprocess.run(
        [sys.executable, str(script), str(folder)], capture_output=True, text=True, timeout=120
    )
    assert done.returncode == 0, done.stderr
    answer = json.loads((folder / "walk.json").read_text("utf-8"))
    if answer["engine"] != "edgechromium":
        pytest.skip("This PC has no WebView2")
    return answer


def test_every_screen_opens_in_both_languages(walk):
    assert not walk["error"]
    for language in ("en", "es"):
        assert {v["name"] for v in walk["seen"] if v["language"] == language} == SCREENS


def test_no_text_is_cut_in_the_smallest_window(walk):
    assert not [(v["name"], v["language"], v["cut"]) for v in walk["seen"] if v["cut"]]


def test_no_text_is_left_unfilled(walk):
    for view in walk["seen"]:
        assert not re.search(r"undefined|null|NaN|{\w+}", view["text"]), view["name"]


def test_keyboard_starts_at_the_title_of_each_screen(walk):
    # The language of the first screen changes without leaving it, so the focus stays there.
    views = [v for v in walk["seen"] if (v["name"], v["language"]) != ("first", "es")]
    assert {v["focus"] for v in views} == {"H1"}


def test_window_starts_with_the_color_of_its_theme():
    assert app.background("dark") != app.background("light")
