# Builds the technician edition: python -m PyInstaller exe/tech.spec
#
# It has the window and the terminal commands. tests/test_build.py checks the result.
from importlib.util import find_spec
from pathlib import Path

PACKAGE = Path(find_spec("cruzdiag").origin).parent
FILES = [
    "locales/en.toml",
    "locales/es.toml",
    "locales/tech/en.toml",
    "locales/tech/es.toml",
    "templates/client_report.html",
    "templates/document.html",
    "ui/common.css",
    "ui/common.js",
    "ui/mark-dark.png",
    "ui/mark-light.png",
    "ui/tech.css",
    "ui/tech.html",
    "ui/tech.js",
    "ui/tokens.css",
]

analysis = Analysis(
    ["tech.py"],
    datas=[(str(PACKAGE / name), str(Path("cruzdiag", name).parent)) for name in FILES],
    excludes=["setuptools"],  # Only used to install packages.
)
EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    name="CruzDiag-Tech",
    console=True,  # The commands need a terminal.
    hide_console="hide-early",  # With a double click there is only the window.
    upx=False,
)
