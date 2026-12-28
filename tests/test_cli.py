import errno
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest
from typer.testing import CliRunner

from cruzdiag import __version__, cli, crash, i18n, settings


@pytest.fixture
def path(tmp_path):
    path = tmp_path / "settings.json"
    settings.save(settings.Settings("es", "light", True), path)
    return path


def run(path, *options):
    return CliRunner().invoke(cli.build(path), ["settings", *options])


def test_folder_is_created_and_remembered(path, tmp_path):
    folder = tmp_path / "new" / "Informes [2026] ñ"
    answer = run(path, "--reports-folder", str(folder))
    assert answer.exit_code == 0 and str(folder) in answer.output
    assert list(folder.iterdir()) == []
    loaded, restored = settings.load(path)
    assert settings.reports_folder(loaded) == folder and not restored
    assert str(folder) in run(path).output


def test_unusable_folder_gives_a_reason_and_changes_nothing(path, tmp_path):
    before = path.read_text("utf-8")
    file = tmp_path / "file.txt"
    file.write_text("mine")
    for folder in ("Informes", "", "D:Informes", str(file), str(file / "x"), str(tmp_path / 'a"')):
        answer = run(path, "--reports-folder", folder)
        assert answer.exit_code == 1 and "No se cambió nada" in answer.output, folder
    assert path.read_text("utf-8") == before and file.read_text() == "mine"


def test_folder_without_permission(path, tmp_path, monkeypatch):
    def denied(self, exist_ok):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(Path, "touch", denied)
    answer = run(path, "--reports-folder", str(tmp_path / "x"))
    assert answer.exit_code == 1 and "Permission denied" in answer.output


def test_reset_only_changes_the_folder(path, tmp_path):
    run(path, "--reports-folder", str(tmp_path / "x"))
    assert run(path, "--reset-reports-folder").exit_code == 0
    assert settings.load(path)[0] == settings.Settings("es", "light", True, "")
    assert "(predeterminada)" in run(path).output


def test_both_options_are_rejected(path, tmp_path):
    folder = tmp_path / "x"
    answer = run(path, "--reports-folder", str(folder), "--reset-reports-folder")
    assert answer.exit_code == 1 and not folder.exists()


def test_a_missing_folder_stays_in_the_settings(path, tmp_path):
    folder = tmp_path / "usb"
    run(path, "--reports-folder", str(folder))
    folder.rmdir()
    assert str(folder) in run(path).output
    assert not folder.exists()


def test_settings_from_before_this_option_still_work(path):
    old = {"language": "es", "theme": "light", "accepted": True}
    path.write_text(json.dumps(old), encoding="utf-8")
    assert settings.load(path) == (settings.Settings("es", "light", True), False)


def test_damaged_settings_are_announced(path):
    path.write_text("{", encoding="utf-8")
    assert i18n.load("en")["settings.restored"] in run(path).output


def test_every_text_of_the_terminal_exists():
    code = "".join(p.read_text("utf-8") for p in Path(cli.__file__).parent.glob("cli*.py"))
    keys = set(
        re.findall(r'"((?:tech|settings|failure|done|incomplete|scanning|choose)\.[a-z_]+)"', code)
    )
    texts = i18n.load("en", technician=True)
    assert len(keys) > 10 and keys <= texts.keys()
    assert {f"tech.{theme}" for theme in settings.THEMES} <= texts.keys()


def test_an_error_in_the_terminal_is_reported(tmp_path, monkeypatch, capsys):
    def broken(path):
        raise ValueError("bug")

    monkeypatch.setattr(cli, "build", broken)
    monkeypatch.setattr(crash, "start_log", lambda folder: None)
    monkeypatch.setattr(crash, "default_folder", lambda: tmp_path)
    monkeypatch.setattr(settings, "default_path", lambda: tmp_path / "settings.json")
    with pytest.raises(SystemExit) as stopped:
        cli.main()
    assert stopped.value.code == 1
    (report,) = (tmp_path / "crashes").iterdir()
    assert report.stem.removeprefix("crash-") in capsys.readouterr().out


def test_client_uses_the_default_folder_and_has_no_terminal():
    code = """
import sys
from pathlib import Path
from unittest.mock import MagicMock
from cruzdiag import app, settings
technician = {"cruzdiag.cli", "cruzdiag.cli_screen", "cruzdiag.cli_settings"}
technician |= {"cruzdiag.cause", "cruzdiag.explain", "cruzdiag.processes"}
technician |= {"cruzdiag.device", "cruzdiag.compare", "typer", "rich", "dns"}
assert not technician & set(sys.modules)
settings.load = lambda path: (settings.Settings(reports_folder="D:/Technician"), False)
used = []
app.create_window = lambda api: used.append(api._folder) or MagicMock()
app.has_webview2 = lambda: True
app.webview.start = lambda: None
app.crash.start_log = lambda folder: None
sys.argv = ["cruzdiag"]
app.main()
assert used == [settings.default_reports_folder()], used
"""
    subprocess.run([sys.executable, "-c", code], check=True, timeout=60)


def test_output_cut_by_another_command_is_not_a_failure(tmp_path):
    """As in ``cruzdiag-tech settings | more`` when ``more`` is closed before the end."""
    code = """
import sys
from pathlib import Path
from cruzdiag import cli, crash, settings
folder = Path(sys.argv.pop())
crash.default_folder = lambda: folder
settings.default_path = lambda: folder / "settings.json"
sys.stdin.read()
cli.main()
"""
    program = subprocess.Popen(
        [sys.executable, "-c", code, "settings", str(tmp_path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    program.stdout.close()  # Before it writes anything.
    program.stdin.close()
    with program.stderr as errors:
        assert errors.read() == b""
    assert program.wait(timeout=60) == 1
    assert (tmp_path / "logs").is_dir() and not (tmp_path / "crashes").exists()


def test_full_output_file_reports_the_error_on_stderr(tmp_path, monkeypatch, capsys):
    class FullFile:
        def reconfigure(self, **options):
            pass

        def write(self, text):
            raise OSError(errno.ENOSPC, "No space left on device")

        def fileno(self):
            return 1

    monkeypatch.setattr(crash, "start_log", lambda folder: None)
    monkeypatch.setattr(crash, "default_folder", lambda: tmp_path)
    monkeypatch.setattr(settings, "default_path", lambda: tmp_path / "settings.json")
    monkeypatch.setattr(cli, "build", lambda path: lambda: print("output"))
    monkeypatch.setattr(cli.os, "dup2", lambda source, target: None)
    with monkeypatch.context() as patch:
        patch.setattr(sys, "stdout", FullFile())
        with pytest.raises(SystemExit) as stopped:
            cli.main()
    assert stopped.value.code == 1
    (report,) = (tmp_path / "crashes").glob("*.json")
    problem = json.loads(report.read_text("utf-8"))
    assert problem["cause"] == "disk_full" and problem["code"] in capsys.readouterr().err


def test_a_failure_that_cannot_be_written_says_why(tmp_path, monkeypatch, capsys):
    def broken(path):
        raise ValueError("bug")

    (tmp_path / "crashes").write_text("a file, so the crash report cannot be written")
    monkeypatch.setattr(cli, "build", broken)
    monkeypatch.setattr(crash, "start_log", lambda folder: None)
    monkeypatch.setattr(crash, "default_folder", lambda: tmp_path)
    monkeypatch.setattr(settings, "default_path", lambda: tmp_path / "settings.json")
    with pytest.raises(SystemExit) as stopped:
        cli.main()
    assert stopped.value.code == 1
    assert i18n.load("en")["failure.not_written"].split("{")[0] in capsys.readouterr().out


def test_settings_that_cannot_be_saved_say_why(path, monkeypatch):
    def denied(*args):
        raise PermissionError(13, "Permission denied")

    before = path.read_text("utf-8")
    monkeypatch.setattr(settings, "save", denied)
    answer = run(path, "--limit", "memory=70,80")
    assert answer.exit_code == 1 and "Permission denied" in answer.output
    assert path.read_text("utf-8") == before


def test_the_version_is_written_in_one_place():
    project = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text("utf-8"))
    assert "version" not in project["project"] and "version" in project["project"]["dynamic"]
    assert project["tool"]["setuptools"]["dynamic"]["version"] == {"attr": "cruzdiag.__version__"}
    assert re.fullmatch(r"\d+\.\d+\.\d+", __version__)


def test_a_double_click_without_a_terminal_opens_the_window(tmp_path, monkeypatch):
    """The newest Windows 11 opens no terminal, so Python has no output."""
    opened = []
    monkeypatch.setattr(cli.tech, "open_window", lambda path: opened.append(path) or 0)
    monkeypatch.setattr(cli.crash, "start_log", lambda folder: None)
    path = tmp_path / "settings.json"
    path.write_text("damaged", "utf-8")  # It also has something to say.
    monkeypatch.setattr(cli.settings, "default_path", lambda: path)
    monkeypatch.setattr(sys, "argv", ["cruzdiag-tech"])
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    with pytest.raises(SystemExit) as end:
        cli.main()
    assert end.value.code == 0 and opened == [path]
