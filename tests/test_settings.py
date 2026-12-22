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
    "content", ["", "{", "[]", '{"language": "fr"}', '{"accepted": "yes"}', '{"other": 1}']
)
def test_damaged_file_restores_defaults(tmp_path, content):
    path = tmp_path / "settings.json"
    path.write_text(content, encoding="utf-8")
    assert settings.load(path) == (settings.Settings(), True)
