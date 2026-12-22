"""Builds the real client .exe in a temporary folder and looks inside it."""

import subprocess
import sys
from pathlib import Path

import pytest
from PyInstaller.archive.readers import CArchiveReader

SPEC = Path(__file__).parents[1] / "exe" / "client.spec"
# A new file is out of the client .exe until someone decides that the client needs it.
MODULES = {
    "app",
    "crash",
    "disk",
    "i18n",
    "model",
    "network",
    "performance",
    "report",
    "scan",
    "settings",
    "startup",
    "storage",
    "temporary",
    "windows",
}
FILES = {
    "locales/en.toml",
    "locales/es.toml",
    "templates/client_report.html",
    "ui/client.css",
    "ui/client.html",
    "ui/client.js",
    "ui/common.css",
    "ui/common.js",
    "ui/mark-dark.png",
    "ui/mark-light.png",
    "ui/tokens.css",
}
LIBRARIES = {
    "bottle",
    "cffi",
    "clr",
    "clr_loader",
    "jinja2",
    "markupsafe",
    "platformdirs",
    "proxy_tools",
    "psutil",
    "pycparser",
    "pythonnet",
    "typing_extensions",
    "webview",
}


@pytest.fixture(scope="module")
def inside(tmp_path_factory) -> tuple[set[str], set[str]]:
    """Names of the modules and of the files of the .exe."""
    folder = tmp_path_factory.mktemp("exe")
    command = [sys.executable, "-m", "PyInstaller", "--noconfirm", str(SPEC)]
    command += ["--distpath", str(folder), "--workpath", str(folder / "work")]
    done = subprocess.run(command, capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stderr[-3000:]
    archive = CArchiveReader(str(folder / "CruzDiag.exe"))
    modules = set(archive.open_embedded_archive("PYZ.pyz").toc)
    return modules, {name.replace("\\", "/") for name in archive.toc}


def test_client_exe_has_only_the_client_part_of_cruzdiag(inside):
    modules, files = inside
    own = {name for name in modules if name.split(".")[0] == "cruzdiag"}
    assert own == {"cruzdiag"} | {f"cruzdiag.{name}" for name in MODULES}
    assert {name for name in files if "cruzdiag" in name} == {f"cruzdiag/{f}" for f in FILES}


def test_client_exe_has_only_the_libraries_of_the_client(inside):
    modules, files = inside
    names = {name.split(".")[0] for name in modules}
    assert names - set(sys.stdlib_module_names) == LIBRARIES | {"cruzdiag"}
    assert not {name.split("/")[0] for name in files} & {"typer", "rich", "dns", "pydantic_core"}
