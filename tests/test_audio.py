"""Sound. The answers of Windows are invented, except in the last tests, which read this PC."""

import json
import re
from pathlib import Path

import psutil
import pytest
from typer.testing import CliRunner

from cruzdiag import app, audio, cause, cli, i18n, scan, tech
from cruzdiag.model import Check, Step

RUNNING = ("running", "automatic")
SPEAKERS = {
    "form": 1,
    "outputs": 2,
    "microphones": 1,
    "volume": {"percent": 40, "muted": False},
}


@pytest.fixture
def windows_says(monkeypatch):
    """``sound`` or a service can be an error, which is what Windows answers then."""

    def say(sound=SPEAKERS, services=(RUNNING, RUNNING)):
        answers, asked = dict(zip(audio.SERVICES, services, strict=True)), []

        def give(name, answer):
            asked.append(name)
            if isinstance(answer, Exception):
                raise answer
            return answer

        monkeypatch.setattr(audio, "ask_service", lambda name: give(name, answers[name]))
        monkeypatch.setattr(audio, "ask_sound", lambda: give("sound", sound))
        return asked

    return say


def scanned(steps=audio.STEPS, symptom="no_audio"):
    session = scan.ScanSession(symptom, steps)
    session.wait()
    return session.result


def found(result):
    return [(check.data, check.status) for check in result.checks]


LATER = ("earlier_failed", "not_tested")


@pytest.mark.parametrize(
    ("services", "data"),
    [
        ((RUNNING, ("stopped", "automatic")), "audio_stopped"),
        ((("stopped", "manual"), RUNNING), "audio_stopped"),
        ((RUNNING, ("stopped", "disabled")), "audio_disabled"),
    ],
)
def test_without_the_service_nothing_else_is_tested(windows_says, services, data):
    asked = windows_says(services=services)
    result = scanned()
    assert found(result) == [(data, "critical"), LATER, LATER]
    assert result.complete and result.to_review == 1 and "sound" not in asked
    assert [root.key for root in cause.causes(result)] == ["audio"]


def test_without_an_output_there_is_no_volume(windows_says):
    windows_says({"form": None})
    result = scanned()
    assert found(result) == [("audio_running", "ok"), ("output_none", "critical"), LATER]
    assert [root.key for root in cause.causes(result)] == ["audio_output"]


@pytest.mark.parametrize("form", [*range(11), -1])
def test_the_kind_of_output(windows_says, form):
    windows_says(SPEAKERS | {"form": form})
    check = scanned().checks[1]
    assert check.data == audio.OUTPUTS.get(form, "output_other") and check.status == "ok"
    assert check.values == {"outputs": 2, "microphones": 1}


@pytest.mark.parametrize(
    ("percent", "muted", "data", "status"),
    [
        (1, False, "volume_level", "ok"),
        (100, False, "volume_level", "ok"),
        (0, False, "volume_level", "warning"),
        (80, True, "volume_muted", "warning"),
    ],
)
def test_muted_or_at_zero_is_a_warning(windows_says, percent, muted, data, status):
    windows_says(SPEAKERS | {"volume": {"percent": percent, "muted": muted}})
    result = scanned()
    assert found(result)[2] == (data, status) and result.checks[2].values == {"n": percent}
    assert [root.key for root in cause.causes(result)] == ["audio_volume"] * (status == "warning")


def test_what_windows_does_not_say_is_skipped(windows_says):
    skipped = ("windows_no_answer", "skipped")
    asked = windows_says(OSError(5, "no"), (psutil.AccessDenied(), RUNNING))
    assert found(scanned()) == [skipped] * 3
    assert asked.count("sound") == 1  # Asked once per scan, even if it fails.
    windows_says(SPEAKERS | {"volume": None}, (RUNNING, ("start_pending", "automatic")))
    assert found(scanned()) == [skipped, ("output_speakers", "ok"), skipped]


def test_one_check_alone_gives_the_same_answer(windows_says):
    windows_says(services=(RUNNING, ("stopped", "automatic")))
    assert found(scanned(audio.STEPS[2:], "manual")) == [LATER]


def test_only_methods_that_read_are_used():
    assert not [name for name in audio.METHODS if not re.match("Get|Enum|Item|Activate|Open", name)]
    code = Path(audio.__file__).read_text("utf-8")
    assert not re.search(r"Set[A-Z]|\.(start|stop|resume|pause)\(", code)
    # The property with the name of a device belongs to another group.
    assert "a45c254e" not in code.lower() and code.count("PropertyKey(_guid") == 1


def test_a_pc_without_sound_still_checks_the_network(windows_says):
    windows_says(services=(("stopped", "disabled"),) * 2)
    layer = Step("adapter", lambda context: Check("adapter", "connected", "ok"), 1, 5, True)
    assert found(scanned((*audio.STEPS, layer), "not_sure"))[-1] == ("connected", "ok")


def test_not_sure_does_every_basic_check_once():
    names = [step.name for step in scan.PLANS["not_sure"]]
    others = {s.name for key, steps in scan.PLANS.items() if key != "not_sure" for s in steps}
    assert len(names) == len(set(names)) == 18 and set(names) == others
    assert not set(names) & {step.name for step in tech.ADVANCED}


def test_not_sure_knows_that_email_cannot_go_out():
    def result(*checks):
        return scan.ScanResult("not_sure", len(checks), list(checks))

    assert result(Check("dns", "names_found", "critical", {"n": 0, "total": 2})).offline
    assert not result(Check("audio", "audio_stopped", "critical")).offline
    assert not result(Check("web", "pages_opened", "warning", {"n": 1, "total": 2})).offline


def test_nothing_gives_sample_results(tmp_path):
    api = app.Api(tmp_path / "settings.json", tmp_path)
    assert "samples" not in api.boot() and "sample" not in scanned(()).to_dict()
    texts = "".join(i18n.load(language, True)[key] for language in i18n.LANGUAGES for key in TEXTS)
    assert texts and not re.search("sample|de ejemplo|de prueba", texts, re.I)
    assert not [key for key in i18n.load("en", True) if key.endswith(("sample", "not_available"))]


TEXTS = ("choose.lead", "choose.time", "symptom.not_sure_text", "home.no_audio")


def test_both_editions_offer_it(windows_says, tmp_path):
    windows_says(SPEAKERS | {"volume": {"percent": 80, "muted": True}})
    client = app.Api(tmp_path / "settings.json", tmp_path / "reports")
    client.accept()
    client.start_scan("no_audio", "quick")
    client._session.wait()
    assert "Muted (volume at 80%)" in client._report(client._session.result)
    window = tech.TechApi(tmp_path / "settings.json", tmp_path / "reports")
    window.start_checks("no_audio", [])
    window._session.wait()
    (root,) = window.explain()["causes"]
    assert (root["key"], root["command"]) == ("audio_volume", cause.COMMANDS["audio_volume"])
    texts = i18n.load("en", technician=True)
    done = CliRunner().invoke(cli.build(tmp_path / "settings.json"), ["scan", "no-audio"])
    assert done.exit_code == 0 and texts["audio_volume.title"] in done.output
    windows_says()
    window.start_checks("no_audio", [])
    window._session.wait()
    assert window.explain()["clean"]


class FakeWindows:
    """Core Audio of an invented PC. ``fails`` has the error of each question."""

    def __init__(self, **fails):
        self.fails = fails

    def __enter__(self):
        return self

    def __exit__(self, *error):
        pass

    def _say(self, name, answer):
        if name in self.fails:
            raise self.fails[name]
        return answer

    def enumerator(self):
        return None

    def get(self, *values):
        return self._say("output", None)

    def form(self, device):
        return 1

    def forms(self, enumerator, flow):
        return [1]

    def volume(self, device):
        return self._say("volume", {"percent": 40, "muted": False})


def test_what_windows_does_not_say_about_the_sound(monkeypatch):
    def ask(**fails):
        monkeypatch.setattr(audio, "_Windows", lambda: FakeWindows(**fails))
        return audio.ask_sound()

    missing = OSError(0, "not found", None, audio.NOT_FOUND - 2**32)
    assert ask(output=missing) == {"form": None}  # This PC has no output.
    with pytest.raises(PermissionError):
        ask(output=PermissionError(13, "denied"))
    found = ask(volume=OSError(5, "failed"))  # The output is still known.
    assert (found["form"], found["volume"]) == (1, None)
    assert ask()["volume"] == {"percent": 40, "muted": False}


def test_this_pc_answers_and_nothing_changes():
    """A PC of GitHub may have no sound, so any known answer is good."""

    def read():
        try:
            return audio.ask_sound()
        except OSError:
            return None

    first = read()
    assert first == read()
    if first and first["form"] is not None:
        assert first["outputs"] >= 1 and first["microphones"] >= 0
    result = scanned()
    assert result.complete and not result.problems
    assert json.dumps(result.to_dict())
