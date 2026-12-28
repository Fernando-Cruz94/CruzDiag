import re
from importlib.resources import files
from pathlib import Path

import pytest

from cruzdiag import full, i18n, scan

CHECK_FILES = (
    "network.py",
    "audio.py",
    "disk.py",
    "performance.py",
    "startup.py",
    "restart.py",
    "closings.py",
    "temporary.py",
    *("space.py", "installed.py", "tuning.py"),
    *("health.py", "events.py", "services.py", "devices.py", "updates.py", "security.py"),
    *("firmware.py", "kernel.py", "drivers.py", "condition.py"),
    "windows.py",
    "scan.py",
    "model.py",
)
UI_FILES = {("common.js", "client.js"): False, ("common.js", "tech.js"): True}


def test_catalogs_have_the_same_keys_and_placeholders():
    en, es = i18n.load("en"), i18n.load("es")
    assert en.keys() == es.keys()
    for key in en:
        assert en[key].strip() and es[key].strip(), key
        assert set(re.findall(r"{[^}]+}", en[key])) == set(re.findall(r"{[^}]+}", es[key])), key


@pytest.mark.parametrize("names, technician", UI_FILES.items())
def test_every_key_used_by_the_interface_exists(names, technician):
    folder = files("cruzdiag").joinpath("ui")
    script = "".join(folder.joinpath(name).read_text("utf-8") for name in names)
    keys = set(re.findall(r'"([a-z]+\.[a-z_]+)"', script))
    assert len(keys) > 40
    assert keys <= i18n.load("en", technician).keys()


def test_every_check_has_its_texts():
    texts = i18n.load("en")
    for symptom, steps in (*scan.PLANS.items(), ("not_sure", full.EVERY)):
        assert f"symptom.{symptom}" in texts and f"symptom.{symptom}_text" in texts
        for step in steps:
            assert f"check.{step.name}" in texts and f"doing.{step.name}" in texts


def test_data_texts_and_code_match():
    folder = Path(scan.__file__).parent
    code = "".join((folder / name).read_text("utf-8") for name in CHECK_FILES)
    keys = {key.removeprefix("data.") for key in i18n.load("en") if key.startswith("data.")}
    used = set(re.findall(r'(?:Check\([\w".]+, |Skipped\()"(\w+)"', code))
    assert used and used <= keys
    assert not [key for key in keys if f'"{key}"' not in code]


def test_unknown_language_is_rejected():
    with pytest.raises(ValueError):
        i18n.load("../en")
