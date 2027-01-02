"""The real windows, with real clicks. ``window_walk.py`` visits the screens."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from cruzdiag import app, i18n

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
        "no_names",
        "done_hidden",
        "email",
        "fallback",
        "faults",
        "choose_full",
        "permission",
        "declined",
        "done_full",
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
        "by_hand",
        "no_match",
        "search",
        "search_check",
        "search_option",
        "advanced",
        "full_mode",
        "deep_mode",
        "declined",
        "scanning",
        "confirm",
        "kept",
        "incomplete",
        "looking",
        "results",
        "item_startup",
        "item_closings",
        "item_log",
        "other_problem",
        "care",
        "own_site",
        "clean",
        "full_results",
        "check_failed",
        "problem",
        "back",
        "reading",
        "device",
        "personal",
        "left",
        "hidden_again",
        "reading_advanced",
        "device_advanced",
        "basic_again",
        "reports_empty",
        "reports",
        "technical",
        "json",
        "customer",
        "ai",
        "nothing_to_compare",
        "compare",
        "received",
        "received_report",
        "not_a_report",
        "moved",
        "updates",
        "no_names",
        "not_saved",
        "saved",
        "results_again",
        "settings",
        "invalid",
        "still_invalid",
        "corrected",
        "ask_reset",
        "reset",
        "settings_tests",
        "settings_solutions",
        "settings_files",
        "faults",
        "failure",
        "stray",
        "solve_preview",
        "solve_ask",
        "solve_not_yet",
        "solve_solved",
        "solve_results",
        "solve_choose",
        "solve_admin",
        "solve_choose_again",
        "solve_undone",
        "solve_startup",
        "solve_left",
        "solve_practice",
        "solve_practised",
        "solve_results_again",
        "solve_not_now",
        "solve_results_more",
        "solve_preview_more",
        "solve_failed",
        "undo_failed",
        "undo_failed_done",
        "fixes",
        "fixes_off",
        "home_off",
        "home_half",
        "history",
        "history_undone",
        "undo_preview",
        "undo_done",
        "home_unfinished",
        "home_results",
        "clean_choose",
        "clean_browsers",
        "clean_chosen",
        "clean_off",
        "clean_preview",
        "clean_done",
        "clean_left",
    },
}


# Seconds. ``CRUZDIAG_SLOW`` makes the window as slow as the machines of GitHub, or more.
LIMIT = 300 if os.environ.get("CRUZDIAG_SLOW") else 120


@pytest.fixture(scope="module", params=SCREENS)
def walk(request, tmp_path_factory) -> dict:
    script = Path(__file__).with_name("window_walk.py")
    # Each theme of the technician has its own window, and both are visited at the same time.
    themes = ("light", "dark") if request.param == "tech" else ("dark",)
    # The same letters in another order: the window shows these paths, and a narrower one could
    # take one line less in only one of the themes.
    names = [f"{request.param}-{letters}" for letters in ("bd", "db")][: len(themes)]
    folders = [tmp_path_factory.mktemp(name, numbered=False) for name in names]
    running = [
        subprocess.Popen(
            [sys.executable, str(script), str(folder), request.param, theme],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        for folder, theme in zip(folders, themes, strict=True)
    ]
    try:
        errors = [process.communicate(timeout=LIMIT)[1] for process in running]
    finally:
        for process in running:
            process.kill()
    assert not any(process.returncode for process in running), errors
    answers = [json.loads((folder / "walk.json").read_text("utf-8")) for folder in folders]
    if any(answer["engine"] != "edgechromium" for answer in answers):
        pytest.skip("This PC has no WebView2")
    keys = ("opened", "seen", "facts", "results", "pages", "saved", "levels", "copied", "searched")
    joined = {key: [item for answer in answers for item in answer[key]] for key in keys}
    error = "".join(answer["error"] for answer in answers)
    return joined | {"error": error, "edition": request.param}


def views(walk, *names) -> list[dict]:
    return [view for view in walk["seen"] if view["name"] in names]


def test_every_screen_opens_in_both_languages(walk):
    assert not walk["error"]
    for language in ("en", "es"):
        seen = {v["name"] for v in walk["seen"] if v["language"] == language}
        assert seen == SCREENS[walk["edition"]]


def test_no_text_is_cut_in_the_smallest_window(walk):
    assert not [(v["name"], v["language"], v["cut"]) for v in walk["seen"] if v["cut"]]


def test_the_font_inside_the_program_is_the_one_shown(walk):
    # Without it, Windows would show another one, with other widths.
    assert not [v["name"] for v in walk["seen"] if "error" in v["fonts"]]
    assert walk["seen"][-1]["fonts"].count("loaded") >= 2


def test_no_text_is_left_unfilled(walk):
    for view in walk["seen"]:
        assert not re.search(r"undefined|null|NaN|{\w+[}:]", view["text"]), view["name"]


def test_keyboard_starts_at_the_title_of_each_screen(walk):
    # Without leaving the screen, the focus stays where it was.
    stayed = {"personal", "not_saved", "saved", "invalid", "corrected", "ask_reset", "reset"}
    stayed |= {"item_startup", "item_closings", "item_log", "other_problem", "care"}
    stayed |= {"opened", "home_gone", "by_hand", "no_match", "search", "confirm", "kept"}
    stayed |= {"search_check", "settings_tests", "settings_solutions", "settings_files"}
    stayed |= {"clean_browsers", "clean_chosen", "solve_startup"}
    stayed |= {"advanced", "full_mode", "deep_mode", "choose_full", "declined", "no_names"}
    stayed |= {"technical", "json", "customer", "ai", "nothing_to_compare", "compare"}
    stayed |= {"not_a_report", "moved", "updates", "solve_ask", "solve_not_yet"}
    moved = [v for v in walk["seen"] if v["name"] not in stayed]
    moved = [v for v in moved if (v["name"], v["language"]) != ("first", "es")]
    assert not [(v["name"], v["focus"]) for v in moved if v["focus"] != "H1"]
    # The question starts at "Keep scanning", and closing it goes back to "Cancel".
    assert {v["focus"] for v in views(walk, "confirm", "kept")} <= {"BUTTON"}


def test_technician_window_has_both_themes_with_the_same_structure(walk):
    if walk["edition"] != "tech":
        pytest.skip("The client has only the dark theme")
    for name in SCREENS["tech"] - {"first", "home_empty"}:
        for language in ("en", "es"):
            dark, light = (
                # The last visit: the first run is always dark.
                [v for v in views(walk, name) if (v["theme"], v["language"]) == (t, language)][-1]
                for t in ("dark", "light")
            )
            assert dark["background"] != light["background"]
            # Tag, position and size. Only the colors change.
            assert [e[:5] for e in dark["layout"]] == [e[:5] for e in light["layout"]], name


def test_technician_home_says_which_pc_it_is_and_opens_the_report(walk):
    if walk["edition"] != "tech":
        pytest.skip("Only the technician has Home")
    for view in views(walk, "home_pc"):
        for text in ("FAMILY-LAPTOP", "José", "Workstations"):
            assert text in view["text"]
    assert walk["opened"] and all(path.endswith("CruzDiag-report.html") for path in walk["opened"])


def test_technician_home_does_not_promise_what_it_cannot(walk):
    if walk["edition"] != "tech":
        pytest.skip("Only the technician has Home")
    for view in views(walk, "home_off", "home_half"):
        texts = i18n.load(view["language"], technician=True)
        if view["name"] == "home_off":  # With the solutions off, nothing offers one.
            assert texts["solve.clean_button"] not in view["text"]
        else:  # One of the two was not checked, so the category is not OK.
            assert texts["done.skipped"].format(n=1) in view["text"]


def test_technician_chooses_checks_by_hand(walk):
    if walk["edition"] != "tech":
        pytest.skip("Only the technician chooses checks")
    network = ["adapter", "local_ip", "router", "internet_ip", "dns", "web"]
    pc = [
        "windows_disk",
        "disk_type",
        "startup",
        "pending_restart",
        "memory",
        "processor",
        "closings",
        "other_disks",
        "temporary",
        "space",
        "installed",
        "windows_settings",
        "audio",
        "audio_output",
        "audio_volume",
    ]
    assert len(walk["facts"]) == 4
    for facts in walk["facts"]:
        assert facts == {
            "empty": True,
            "symptom": [*pc, *network],
            "without_router": [*pc, *network[:2]],
            "by_hand": [name for name in pc if name != "memory"] + network[:5],
            "radios": 0,
            "lines": [8, 7, 7, 7, 5, 6, 6],  # Of each tab. The advanced ones are turned off.
        }


def test_technician_searches_everything(walk):
    if walk["edition"] != "tech":
        pytest.skip("Only the technician has the search")
    assert len(walk["searched"]) == 4
    network = {"adapter", "router", "internet_ip", "dns", "web", "connection"}
    for found in walk["searched"]:
        assert found["focus"] == "find" and found["closed"]
        assert {f"check:{name}" for name in network} <= set(found["internet"])
        assert "symptom:no_internet" in found["internet"]
        assert {"symptom:no_audio", "check:audio_volume", "fix:audio_volume"} <= set(found["sound"])
        assert "check:windows_disk" in found["disk"]  # Accents and capital letters do not count.
        assert all(len(found[name]) <= 8 for name in ("internet", "sound", "disk"))
        assert found["off"] == ["sec", []]  # It needs the Advanced level, and the window says so.
        assert found["check"] == ["dns", ["adapter", "local_ip", "router", "internet_ip", "dns"]]
    assert all("xyz <b>" in view["text"] for view in views(walk, "no_match"))
    for view in views(walk, "search_check"):
        texts = i18n.load(view["language"], technician=True)
        assert texts["scan.needs_more"].format(name=texts["check.bitlocker"]) in view["text"]


def test_technician_chooses_the_level(walk):
    if walk["edition"] != "tech":
        pytest.skip("The client never sees the levels")
    assert len(walk["levels"]) == 4
    for facts in walk["levels"]:
        everything = facts["advanced"]
        assert everything[0] == "disk_health" and len(everything) == 31 and facts["off"]
        assert facts["basic"] == [n for n in everything[10:] if n != "memory"]
    for view in views(walk, "advanced", "declined", "scan"):
        texts = i18n.load(view["language"], technician=True)
        assert (texts["scan.needs_admin"] in view["text"]) == (view["name"] != "scan")
        assert (texts["scan.admin_declined"] in view["text"]) == (view["name"] == "declined")


def test_technician_sees_each_check_while_it_scans(walk):
    if walk["edition"] != "tech":
        pytest.skip("The client only sees the progress")
    for view in views(walk, "scanning", "kept"):
        english = view["language"] == "en"
        assert ("4 of 21" if english else "4 de 21") in view["text"]
        # Each category says how far it is. Only the ones that have not begun are waiting.
        assert ("2 of 5" if english else "2 de 5") in view["text"]
        assert view["text"].count("Waiting" if english else "En espera") == 3
        assert len(re.findall(r"\d\d:\d\d:\d\d", view["text"])) == 3
    for view in views(walk, "incomplete"):
        assert ("3 of 21" if view["language"] == "en" else "3 de 21") in view["text"]


def test_technician_results_count_every_check(walk):
    if walk["edition"] != "tech":
        pytest.skip("Only the technician sees the count of each status")
    seen = views(walk, "incomplete", "results")
    assert len(seen) == 8 and len(views(walk, "item_log")) == 4
    for view in seen:
        head = view["text"].split("CruzDiag", 1)[1]
        counts = re.findall(r"^(\d+) [^\d\n.]+$", head, re.M)
        assert sum(map(int, counts)) == 21, view["text"]
    for view in views(walk, "item_log"):  # The internet layer cleared the router.
        assert view["text"].count("correct" if view["language"] == "en" else "corregido") == 1


def test_technician_results_explain_each_problem(walk):
    if walk["edition"] != "tech":
        pytest.skip("Only the technician sees the cause")
    assert len(walk["results"]) == 4
    for facts in walk["results"]:
        # The Windows disk is the main problem. The first of the others is the network.
        assert facts["copied"] == "ipconfig /all" and facts["main"] == "windows_disk"
        assert facts["button"] in ("Copied", "Copiado")
        # Every check is in its tab, and every problem is also in the first one.
        tabs, lines = facts["tabs"], facts["items"]
        assert tabs == ["important", "disk", "perf", "net", "win", "dev", "fail"]
        assert sum(len(lines[tab]) for tab in tabs[1:]) == 21
        assert max(len(lines[tab]) for tab in tabs[1:]) <= 8
        important = lines["important"]
        assert important[:2] == ["cause:windows_disk", "cause:dns_this_pc"]
        assert important[-2:] == ["check:startup", "log"] and len(important) == 9
        assert facts["arrow"] == ["disk", "disk"]
        assert facts["twice"] == [2, True]  # Of three. And the focus did not move.
    for view in walk["seen"]:
        texts = i18n.load(view["language"], technician=True)
        shown = {
            key: texts[f"root.{key}"] in view["text"]
            for key in ("title", "main", "looking", "stopped_early", "none_low_disk")
        }
        expected = {
            "looking": {"looking"},
            "incomplete": {"main"},
            "results": {"main"},
            "own_site": {"main"},
            "clean": {"none_low_disk"},
            "check_failed": {"main"},
        }.get(view["name"])
        if expected is not None:
            assert {key for key, found in shown.items() if found} == expected, view["name"]


def test_technician_full_mode_has_a_conclusion_and_prevention(walk):
    if walk["edition"] != "tech":
        pytest.skip("The client never sees a conclusion")
    keys = ("root.conclusion", "verdict.fixable", "root.care", "root.evidence")
    keys += ("battery.title", "confidence.confirmed", "stability.title")
    for view in views(walk, "full_results"):
        texts = i18n.load(view["language"], technician=True)
        assert not [key for key in keys if texts[key] not in view["text"]]
    for view in views(walk, "care"):
        assert i18n.load(view["language"], technician=True)["care.backup"] in view["text"]
    for view in views(walk, "results", "clean"):
        texts = i18n.load(view["language"], technician=True)
        assert texts["root.conclusion"] not in view["text"]


def test_technician_solves_a_problem_and_undoes_it(walk):
    if walk["edition"] != "tech":
        pytest.skip("Only the technician solves")
    texts = {code: i18n.load(code, technician=True) for code in i18n.LANGUAGES}
    for name, keys in {
        "solve_preview": ("solve.undo_yes", "change.mute", "change.volume"),
        "solve_ask": ("solve.ask_text", "solve.no"),
        "solve_solved": ("outcome.solved_text", "solve.undo", "solve.to_results"),
        "solve_results": ("outcome.solved",),
        "solve_undone": ("outcome.undone",),
        "solve_startup": ("solve.startup_button", "solve.startup_note"),
        "undo_done": ("outcome.undone_text", "solve.to_history"),
        "history_undone": ("outcome.undone", "solve.history_lead"),
        "solve_choose": ("solve.choose_text",),
        "solve_admin": ("solve.needs_admin", "scan.restart_admin"),
        "solve_practice": ("solve.practice",),
        "solve_practised": ("outcome.practice_text",),
        "solve_failed": ("outcome.failed_text", "solve.stopped", "solve.not_made", "solve.undo"),
        "undo_failed_done": ("outcome.undone_text",),
        "solve_not_now": ("solve.already_fine",),
        "fixes": ("fixes.known", "fix.dns_this_pc", "solve.button", "outcome.solved"),
        "fixes_off": ("fixes.off", "fixes.open_settings"),
        "clean_off": ("fixes.off", "fixes.open_settings"),
        "clean_browsers": ("place.browser_chrome", "clean.leftovers", "solve.undo_never"),
        "clean_chosen": ("clean.drop", "solve.undo_never"),
        "home_off": ("windows_disk.title", "home.see_problem"),
        "home_results": ("windows_disk.title", "solve.clean_button", "home.see_problem"),
        "clean_choose": ("solve.group_free", "solve.group_lose", "place_note.recycle_bin"),
        "clean_preview": (
            "solve.undo_never",
            "solve.disk_unknown",
            "change.close",
            "place.browser_chrome",
        ),
        "clean_done": ("solve.recovered", "value.deleted", "solve.to_home"),
        "home_unfinished": ("solve.unfinished_text", "solve.back", "solve.keep"),
    }.items():
        seen = views(walk, name)
        assert seen
        for view in seen:
            assert all(texts[view["language"]][key] in view["text"] for key in keys), name
    for view in views(walk, "solve_ask"):  # Enter alone never changes anything.
        assert view["chosen"] == "notYet"


def test_the_client_explains_the_permission_and_can_go_on_without_it(walk):
    if walk["edition"] != "client":
        pytest.skip("The technician restarts from the list of checks")
    for view in views(walk, "permission", "declined", "done_full"):
        texts = i18n.load(view["language"])
        declined = texts["permission.declined"] in view["text"]
        assert declined == (view["name"] == "declined")
        assert (texts["done.title_full"] in view["text"]) == (view["name"] == "done_full")


def test_technician_sees_other_servers_sites_and_programs(walk):
    if walk["edition"] != "tech":
        pytest.skip("Only the technician sees them")
    for facts in walk["results"]:
        for text in (
            "1.1.1.1",
            "8.8.8.8",
            "a-program-with-a-long-name-4.exe",
            "a-program-that-fails-4.exe",
            "Invented program 9",
        ):
            assert text in facts["texts"], text
    for view in views(walk, "own_site"):
        assert view["text"].count("intranet.") == 2  # The site, and the command to copy.
    assert not any("intranet." in view["text"] for view in views(walk, "clean", "results"))


def test_technician_sees_private_data_only_after_asking(walk):
    if walk["edition"] != "tech":
        pytest.skip("Only the technician has the device sheet")
    assert {v["name"] for v in walk["seen"] if "INVENTED" in v["text"]} == {"personal"}
    for view in views(walk, "device", "hidden_again"):
        texts = i18n.load(view["language"], technician=True)
        assert view["text"].count(texts["device.hidden"]) == 3 and "03:04" in view["text"]
        for text in ("status.ok", "status.skipped", "device.not_present"):
            assert texts[text] in view["text"]


def test_the_advanced_part_of_the_sheet_follows_the_level(walk):
    if walk["edition"] != "tech":
        pytest.skip("Only the technician has the device sheet")
    for view in views(walk, "device", "reading_advanced", "device_advanced", "basic_again"):
        texts, name = i18n.load(view["language"], technician=True), view["name"]
        advanced = name in ("reading_advanced", "device_advanced")
        assert (texts["check.firewall"] in view["text"]) == advanced
        assert (texts["data.needs_admin"] in view["text"]) == advanced
        reading = texts["device.reading"].format(name=texts["check.updates"]) in view["text"]
        assert reading == (name == "reading_advanced")


def test_technician_report_is_shown_saved_and_never_lost(walk):
    if walk["edition"] != "tech":
        pytest.skip("The client has its own preview")
    assert len(walk["pages"]) == 4 and all("<table>" in page for page in walk["pages"])
    for view in views(walk, "saved"):
        assert "chosen" in view["text"]
    for view in views(walk, "results_again"):
        before = next(
            v for v in views(walk, "back") if all(v[k] == view[k] for k in ("theme", "language"))
        )
        assert view["text"] == before["text"]


def test_the_names_are_shown_until_they_are_hidden(walk):
    client = walk["edition"] == "client"
    for view in views(walk, "done", "incomplete", "preview") if client else views(walk, "results"):
        assert "FAMILY-LAPTOP" in view["text"] and "José" in view["text"], view["name"]
    for view in views(walk, "no_names", "done_hidden"):
        texts = i18n.load(view["language"])
        shown = view["text"] + view["page"]
        assert "FAMILY-LAPTOP" not in shown and "José" not in shown
        assert shown.count(texts["identity.hidden"]) == 2 and "Maker Laptop 5" in shown


def test_technician_settings_marks_what_is_wrong(walk):
    if walk["edition"] != "tech":
        pytest.skip("The client only chooses the language")
    for view in views(walk, "invalid", "still_invalid", "corrected", "reset", "settings"):
        texts = i18n.load(view["language"], technician=True)
        shown = [f"bad_{k}" for k in ("used", "free_gb", "server", "site")]
        found = [texts[f"options.{key}"] in view["text"] for key in shown]
        assert found == [view["name"] in ("invalid", "still_invalid")] * 4, view["name"]
    assert len(walk["saved"]) == 4
    for kept, corrected in walk["saved"]:
        assert kept["limits"]["memory"] == [85, 95] and "9.9.9.9" not in kept["servers"]
        assert corrected["limits"]["memory"] == [80, 95] and "9.9.9.9" in corrected["servers"]
        assert len(kept["sites"]) == 1


def test_technician_makes_every_document_of_a_scan(walk):
    if walk["edition"] != "tech":
        pytest.skip("The client only has its report")
    for view in walk["seen"]:
        texts, page = i18n.load(view["language"], technician=True), view["page"]
        if view["name"] in ("technical", "customer", "compare"):
            assert f"<h1>{texts['documents.' + view['name'] + '_title']}" in page
            assert ("data:image/png" in page) == (view["name"] != "technical")
        elif view["name"] == "ai":
            assert texts["documents.ai_data"] in page
            assert "FAMILY-LAPTOP" not in page and "José" not in page
        elif view["name"] == "nothing_to_compare":
            assert not page and texts["reports.no_other"] in view["text"]
        elif view["name"] in ("received", "received_report"):
            shown = view["text"] + page
            assert "OTHER-LAPTOP" in shown and "FAMILY-LAPTOP" not in shown
            if view["name"] == "received":
                assert "2026-01-02 03:04" in shown and texts["disk_health.title"] in shown
        elif view["name"] == "not_a_report":
            assert texts["received.not_a_report"] in view["text"]
        elif view["name"] == "updates":
            assert texts["options.update_new"].split("{")[0] in view["text"]
    assert len(walk["copied"]) == 4
    for ticket, text, case in walk["copied"]:
        assert "FAMILY-LAPTOP" in ticket and "CASE-7" in ticket and case
        assert text.startswith("# ") and "FAMILY-LAPTOP" not in text


def test_client_sees_the_lists_of_the_report_before_sending_it(walk):
    if walk["edition"] != "client":
        pytest.skip("The technician sees the page itself")
    for view in views(walk, "preview", "no_names"):
        texts = i18n.load(view["language"])
        assert texts["details.closings"] in view["text"] and "an-app.exe" in view["text"]


def light_of(color: str) -> float:
    parts = [int(color[n : n + 2], 16) / 255 for n in (1, 3, 5)]
    parts = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts]
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_the_colors_of_each_theme_can_be_read(theme):
    css = Path(app.__file__).with_name("ui").joinpath("tokens.css").read_text("utf-8")
    block = css.split(f'[data-theme="{theme}"] {{')[1].split("}")[0]
    colors = dict(re.findall(r"--([\w-]+): (#\w{6});", block))
    pairs = [(text, back) for text in ("text", "muted") for back in ("bg", "panel", "card")]
    pairs += [(status, back) for status in ("ok", "warn", "crit") for back in ("panel", "card")]
    pairs += [("on-accent", "accent"), ("on-accent", "accent-hover")]
    pairs += [("on-green", "green"), ("on-green", "green-hover")]
    pairs += [("text", "crit-back"), ("text", "warn-back")]
    for text, back in pairs:
        dark, light = sorted((light_of(colors[text]), light_of(colors[back])))
        assert (light + 0.05) / (dark + 0.05) >= 4.5, (text, back)


def test_window_starts_with_the_color_of_its_theme():
    assert app.background("dark") != app.background("light")


def test_technician_deep_mode_says_how_long_it_takes_and_how_it_goes(walk):
    if walk["edition"] == "client":
        pytest.skip("The client has no deep mode")
    for view in views(walk, "deep_mode"):
        texts = i18n.load(view["language"], technician=True)
        assert texts["scan.deep_note"] in view["text"] and " min" in view["text"]
        assert texts["scan.deep_basic"] not in view["text"]
        assert texts["check.disk_read"] in view["text"]
    for view in views(walk, "scanning"):
        assert "50 %" in view["text"]


@pytest.mark.parametrize("page", ("client.html", "tech.html"))
def test_the_window_cannot_load_anything_from_outside(page):
    html = Path(app.__file__).with_name("ui").joinpath(page).read_text("utf-8")
    policy = re.search(r'Content-Security-Policy" content="([^"]+)"', html)[1]
    assert "default-src 'none'" in policy and "http" not in policy and "unsafe-eval" not in policy
    assert "'unsafe-inline'" not in re.search(r"script-src[^;]*", policy)[0]


def test_an_older_webview2_still_shows_what_is_chosen():
    """Windows 10 may have one that does not know :has() or color-mix()."""
    folder = Path(app.__file__).with_name("ui")
    css = (folder / "tech.css").read_text("utf-8")
    hidden = [line for line in css.splitlines() if "opacity: 0;" in line and "input" in line]
    assert hidden and all(line.startswith("@supports selector(:has(*))") for line in hidden)
    for line in css.splitlines():
        for name in re.findall(r"(background|border): [^;]*color-mix", line):
            assert len(re.findall(rf"[ {{]{name}: ", line)) == 2, line
    assert all("Segoe MDL2 Assets" in p.read_text("utf-8") for p in [folder / "tokens.css"])
