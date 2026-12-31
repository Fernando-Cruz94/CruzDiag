"""Builds the two real .exe in a temporary folder and looks inside them."""

import hashlib
import os
import runpy
import subprocess
import sys
from pathlib import Path

import pefile
import pytest
from PyInstaller.archive.readers import CArchiveReader

ROOT = Path(__file__).parents[1]
NAMES = {"client": "CruzDiag.exe", "tech": "CruzDiag-Tech.exe"}
# A new file is out of the client .exe until someone decides that the client needs it.
MODULES = {
    "admin",
    "condition",
    "devices",
    "drivers",
    "events",
    "firmware",
    "full",
    "health",
    "installed",
    "kernel",
    "security",
    "services",
    "space",
    "tuning",
    "updates",
    "app",
    "audio",
    "closings",
    "crash",
    "details",
    "disk",
    "i18n",
    "identity",
    "model",
    "network",
    "performance",
    "report",
    "restart",
    "scan",
    "settings",
    "startup",
    "storage",
    "temporary",
    "windows",
}
FILES = {
    "THIRD_PARTY_NOTICES.txt",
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
    "ui/urbanist-500.woff2",
    "ui/urbanist-600.woff2",
    "ui/urbanist-700.woff2",
    "ui/urbanist-ext-500.woff2",
    "ui/urbanist-ext-600.woff2",
    "ui/urbanist-ext-700.woff2",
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
def built(tmp_path_factory) -> dict[str, Path]:
    """The two programs, built at the same time."""
    folders = {edition: tmp_path_factory.mktemp(edition) for edition in NAMES}
    running = [
        subprocess.Popen(
            [sys.executable, "-m", "PyInstaller", "--noconfirm"]
            + [str(ROOT / "exe" / f"{edition}.spec")]
            + ["--distpath", str(folder), "--workpath", str(folder / "work")],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
        )
        for edition, folder in folders.items()
    ]
    errors = [process.communicate(timeout=300)[1] for process in running]
    assert not any(process.returncode for process in running), [e[-3000:] for e in errors]
    return {edition: folder / NAMES[edition] for edition, folder in folders.items()}


def look(program: Path) -> tuple[set[str], set[str]]:
    """Names of the modules and of the files of the .exe."""
    archive = CArchiveReader(str(program))
    modules = set(archive.open_embedded_archive("PYZ.pyz").toc)
    return modules, {name.replace("\\", "/") for name in archive.toc}


def own(modules: set[str]) -> set[str]:
    return {name.partition(".")[2] for name in modules if name.split(".")[0] == "cruzdiag"} - {""}


def test_client_exe_has_only_the_client_part_of_cruzdiag(built):
    modules, files = look(built["client"])
    assert own(modules) == MODULES  # Nothing of the solutions, for example.
    assert {name for name in files if "cruzdiag" in name} == {f"cruzdiag/{f}" for f in FILES}


def test_client_exe_has_only_the_libraries_of_the_client(built):
    modules, files = look(built["client"])
    names = {name.split(".")[0] for name in modules}
    assert names - set(sys.stdlib_module_names) == LIBRARIES | {"cruzdiag"}
    assert not {name.split("/")[0] for name in files} & {"typer", "rich", "dns", "pydantic_core"}


def test_technician_exe_has_everything_but_the_client_window(built):
    package = ROOT / "src" / "cruzdiag"
    modules, files = look(built["tech"])
    names = {path.stem for path in package.glob("*.py")} - {"__init__", "__main__"}
    solutions = {path.stem for path in (package / "solutions").glob("*.py")} - {"__init__"}
    assert own(modules) == names | {"solutions"} | {f"solutions.{name}" for name in solutions}
    data = {
        path.relative_to(package).as_posix()
        for folder in ("locales", "templates", "ui")
        for path in (package / folder).rglob("*.*")
    }
    expected = {f"cruzdiag/{name}" for name in data if not name.startswith("ui/client.")}
    expected.add("cruzdiag/THIRD_PARTY_NOTICES.txt")
    assert {name for name in files if "cruzdiag" in name} == expected


def test_technician_exe_runs_its_commands(built, tmp_path):
    folders = {f"WIN_PD_OVERRIDE_{n}": str(tmp_path) for n in ("LOCAL_APPDATA", "PERSONAL")}
    done = subprocess.run(
        [built["tech"], "settings", "--limit", "memory=70,80"],
        env=os.environ | folders,
        capture_output=True,
        timeout=60,
    )
    assert done.returncode == 0 and b"Warning 70, Critical 80" in done.stdout, done
    assert (tmp_path / "CruzDiag" / "settings.json").exists()


@pytest.mark.parametrize("edition", NAMES)
def test_every_library_inside_has_its_license(built, edition):
    """Without it, the .exe could not be given to anyone."""
    modules, _ = look(built[edition])
    inside = {name.split(".")[0] for name in modules} - set(sys.stdlib_module_names) - {"cruzdiag"}
    names = {"clr": "pythonnet", "dns": "dnspython", "markdown_it": "markdown_it_py"}
    names["webview"] = "pywebview"
    notices = CArchiveReader(str(built[edition])).extract("cruzdiag\\THIRD_PARTY_NOTICES.txt")
    titles = [line for line in notices.decode("utf-8").splitlines() if line.startswith("## ")]
    found = {title.split()[1].lower().replace("-", "_") for title in titles}
    assert {names.get(name, name) for name in inside} <= found
    assert {"python", "microsoft", "pyinstaller"} <= found


def resources(program: Path, kind: str) -> list[bytes]:
    with pefile.PE(str(program), fast_load=True) as image:
        image.parse_data_directories([pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
        entries = [
            leaf.data.struct
            for group in image.DIRECTORY_ENTRY_RESOURCE.entries
            if group.id == pefile.RESOURCE_TYPE[kind]
            for item in group.directory.entries
            for leaf in item.directory.entries
        ]
        return [image.get_data(entry.OffsetToData, entry.Size) for entry in entries]


def test_both_have_the_icon_and_only_the_technician_the_console_policy(built):
    icon = (ROOT / "exe" / "cruzdiag.ico").read_bytes()
    for edition, program in built.items():
        images = resources(program, "RT_ICON")
        assert len(images) == 9 and all(image in icon for image in images)
        (manifest,) = resources(program, "RT_MANIFEST")
        assert (b">detached<" in manifest) == (edition == "tech")
        # Without the Id of Windows 10 and 11, Windows says that it is an older one.
        assert b"{8e0f7a12-bfb3-4fe8-b9a5-48fd50a15a9a}" in manifest


def test_the_sums_are_the_ones_of_the_files(tmp_path):
    build = runpy.run_path(str(ROOT / "exe" / "build.py"))
    assert build["PROGRAMS"] == NAMES
    for name in NAMES.values():
        (tmp_path / name).write_bytes(name.encode())
    expected = [f"{hashlib.sha256(n.encode()).hexdigest()}  {n}" for n in NAMES.values()]
    for editions in ([*NAMES], ["client"]):
        lines = build["write_sums"](tmp_path, editions).read_text("ascii").splitlines()
        assert lines == expected[: len(editions)]


def test_only_the_client_is_published():
    text = (ROOT / ".github" / "workflows" / "release.yml").read_text("utf-8")
    assert "exe/build.py client\n" in text and "Tech" not in text
