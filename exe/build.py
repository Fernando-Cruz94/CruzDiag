"""Builds the two .exe in ``dist`` and writes their SHA-256 next to them: python exe/build.py

With the SHA-256, whoever downloads a file can check that it arrived whole and was not changed.
"""

import hashlib
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent
DIST = HERE.parent / "dist"
PROGRAMS = {"client": "CruzDiag.exe", "tech": "CruzDiag-Tech.exe"}
SUMS = "SHA256SUMS.txt"


def write_sums(folder: Path) -> Path:
    """One line for each program, as the usual tools write and read them."""
    lines = []
    for name in PROGRAMS.values():
        with open(folder / name, "rb") as program:
            lines.append(f"{hashlib.file_digest(program, 'sha256').hexdigest()}  {name}\n")
    path = folder / SUMS
    path.write_text("".join(lines), "ascii", newline="\n")
    return path


def main() -> None:
    (DIST / SUMS).unlink(missing_ok=True)  # The old one would not match the new programs.
    command = [sys.executable, "-m", "PyInstaller", "--noconfirm"]
    command += ["--distpath", str(DIST), "--workpath", str(HERE.parent / "build")]
    running = [subprocess.Popen([*command, str(HERE / f"{edition}.spec")]) for edition in PROGRAMS]
    if any([program.wait() for program in running]):  # The list waits for both.
        sys.exit("A program could not be built")
    print(write_sums(DIST).read_text("ascii"))


if __name__ == "__main__":
    main()
