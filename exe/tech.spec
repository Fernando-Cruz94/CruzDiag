# Builds the technician edition: python -m PyInstaller exe/tech.spec
#
# It has the window and the terminal commands. tests/test_build.py checks the result.
from importlib.util import find_spec
from pathlib import Path

PACKAGE = Path(find_spec("cruzdiag").origin).parent
NOTICES = Path(SPECPATH).parent / "THIRD_PARTY_NOTICES.md"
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
    "ui/urbanist-500.woff2",
    "ui/urbanist-600.woff2",
    "ui/urbanist-700.woff2",
    "ui/urbanist-ext-500.woff2",
    "ui/urbanist-ext-600.woff2",
    "ui/urbanist-ext-700.woff2",
]

analysis = Analysis(
    ["tech.py"],
    datas=[(str(PACKAGE / name), str(Path("cruzdiag", name).parent)) for name in FILES],
    excludes=["setuptools"],  # Only used to install packages.
)
# As .txt, so any PC can open it.
analysis.datas.append(("cruzdiag/THIRD_PARTY_NOTICES.txt", str(NOTICES), "DATA"))
EXE(
    PYZ(analysis.pure),
    analysis.scripts,
    analysis.binaries,
    analysis.datas,
    name="CruzDiag-Tech",
    icon="cruzdiag.ico",
    console=True,  # The commands need a terminal.
    # With a double click there is only the window. The newest Windows 11 reads it in the manifest
    # and opens no terminal. The others open one, and this hides it.
    manifest="tech.manifest",
    hide_console="hide-early",
    upx=False,
)
