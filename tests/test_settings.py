import json

import pytest

from cruzdiag import settings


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
