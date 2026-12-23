import json
import multiprocessing
from concurrent.futures import ThreadPoolExecutor

import pytest

from cruzdiag import settings, storage


def test_first_run_uses_defaults(tmp_path):
    loaded, restored = settings.load(tmp_path / "settings.json")
    assert loaded == settings.Settings("en", "dark", False)
    assert not restored


def test_save_and_load(tmp_path):
    path = tmp_path / "folder" / "settings.json"
    settings.save(settings.Settings("es", "light", True), path)
    assert settings.load(path) == (settings.Settings("es", "light", True), False)
    assert [item.name for item in path.parent.iterdir()] == ["settings.json"]


@pytest.mark.parametrize(
    "content", ["", "{", "[]", '{"language": "fr"}', '{"accepted": "yes"}', "null"]
)
def test_damaged_file_restores_defaults(tmp_path, content):
    path = tmp_path / "settings.json"
    path.write_text(content, encoding="utf-8")
    assert settings.load(path) == (settings.Settings(), True)
    settings.save(settings.Settings(), path)
    assert settings.damaged_copy(path).read_text("utf-8") == content


def test_damaged_file_that_cannot_be_copied_still_opens(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{", encoding="utf-8")
    settings.damaged_copy(path).mkdir()
    assert settings.load(path) == (settings.Settings(), True)


def test_options_of_a_newer_version_are_ignored(tmp_path):
    path = tmp_path / "settings.json"
    newer = {"language": "es", "theme": "light", "accepted": True, "new_option": 1}
    path.write_text(json.dumps(newer), encoding="utf-8")
    assert settings.load(path) == (settings.Settings("es", "light", True), False)
    assert not settings.damaged_copy(path).exists()


def test_several_changes_at_once_are_all_saved(tmp_path):
    """The window saves each field when it changes, and each time in its own thread."""
    path = tmp_path / "settings.json"
    current = settings.Settings(limits={f"invented_{n}": [] for n in range(200)})

    def change(number):
        current.limits[f"invented_{number}"] = [number, number + 1]
        settings.save(current, path)

    with ThreadPoolExecutor(8) as threads:
        list(threads.map(change, range(200)))  # Here an error of any thread would be raised.
    assert json.loads(path.read_text("utf-8"))["limits"] == current.limits
    assert all(current.limits.values())


def test_two_open_programs_keep_the_changes_of_both(tmp_path):
    path = tmp_path / "settings.json"
    settings.save(settings.Settings(), path)
    (window, _), (terminal, _) = settings.load(path), settings.load(path)
    terminal.dns_servers = ["9.9.9.9"]
    terminal.limits["memory"] = [70, 80]
    settings.save(terminal, path)
    window.theme = "light"
    settings.save(window, path)
    window.language = "es"  # Its second change must not bring back the old servers either.
    settings.save(window, path)
    saved, _ = settings.load(path)
    assert (saved.dns_servers, saved.limits) == (["9.9.9.9"], {"memory": [70, 80]})
    assert (saved.theme, saved.language) == ("light", "es")


def _save_theme(path, ready, start, finished):
    window, _ = settings.load(path)
    window.theme = "light"
    ready.set()
    assert start.wait(15)
    settings.save(window, path)
    finished.set()


def test_simultaneous_saves_in_two_processes(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    settings.save(settings.Settings(), path)
    terminal, _ = settings.load(path)
    terminal.dns_servers = ["9.9.9.9"]
    ready, start, finished = (multiprocessing.Event() for _ in range(3))
    window = multiprocessing.Process(target=_save_theme, args=(path, ready, start, finished))
    replace = storage.replace

    def pause_before_write(path, text):
        # Let the other process try to save after our read but before our replacement.
        start.set()
        finished.wait(0.5)
        replace(path, text)

    monkeypatch.setattr(storage, "replace", pause_before_write)
    window.start()
    try:
        assert ready.wait(15)
        settings.save(terminal, path)
        window.join(15)
        assert window.exitcode == 0
    finally:
        if window.is_alive():
            window.terminate()
            window.join(5)
    saved, _ = settings.load(path)
    assert (saved.theme, saved.dns_servers) == ("light", ["9.9.9.9"])


def test_limits_are_merged_individually_even_after_a_reset(tmp_path):
    path = tmp_path / "settings.json"
    (window, _), (terminal, _) = settings.load(path), settings.load(path)
    terminal.limits["memory"] = [70, 80]
    settings.save(terminal, path)
    window.limits["processor"] = [65, 75]
    settings.save(window, path)
    assert settings.load(path)[0].limits == {"memory": [70, 80], "processor": [65, 75]}
    settings.reset_tests(terminal)
    settings.save(terminal, path)
    window.limits["disk_gb"] = [30, 10]
    settings.save(window, path)
    assert settings.load(path)[0].limits == {"disk_gb": [30, 10]}


def test_the_last_program_wins_when_both_change_the_same(tmp_path):
    path = tmp_path / "settings.json"
    (window, _), (terminal, _) = settings.load(path), settings.load(path)
    terminal.theme, terminal.level = "light", "advanced"
    settings.save(terminal, path)
    window.level = "advanced"
    settings.save(window, path)
    window.level = "basic"
    settings.save(window, path)
    saved, _ = settings.load(path)
    assert (saved.theme, saved.level) == ("light", "basic")


def test_a_file_damaged_while_the_program_is_open_is_written_again(tmp_path):
    path = tmp_path / "settings.json"
    window, _ = settings.load(path)
    path.write_text("{", encoding="utf-8")
    window.language = "es"
    settings.save(window, path)
    assert settings.load(path) == (settings.Settings("es"), False)


def test_a_failed_save_is_logged_and_leaves_nothing_behind(tmp_path, monkeypatch, caplog):
    path = tmp_path / "settings.json"
    settings.save(settings.Settings(), path)
    before = path.read_text("utf-8")

    def in_use(source, target):
        raise PermissionError(13, "in use", str(target))

    with monkeypatch.context() as patch:
        patch.setattr(storage.os, "replace", in_use)
        with pytest.raises(PermissionError):
            settings.save(settings.Settings("es"), path)
    assert path.read_text("utf-8") == before
    assert [item.name for item in tmp_path.iterdir()] == ["settings.json"]
    # The folder has the name of the user, so it does not go to the log.
    assert caplog.messages == ["settings.json not written: PermissionError 13"]


def test_a_damaged_file_leaves_why_in_the_log(tmp_path, caplog):
    path = tmp_path / "settings.json"
    path.write_text('{"language": "secret"}', encoding="utf-8")
    settings.load(path)
    assert caplog.messages == ["settings.json not read: ValueError"]
