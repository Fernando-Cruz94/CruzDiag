# Builds the client edition: python -m PyInstaller exe/client.spec
#
# Only the files listed here go inside, so a new file of the technician stays out by default.
# tests/test_build.py checks the result.
from importlib.util import find_spec
from pathlib import Path

PACKAGE = Path(find_spec("cruzdiag").origin).parent
NOTICES = Path(SPECPATH).parent / "THIRD_PARTY_NOTICES.md"
FILES = [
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
]

analysis = Analysis(
    ["client.py"],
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
    name="CruzDiag",
    icon="cruzdiag.ico",
    console=False,
    upx=False,
)
