"""Everything to run before uploading: python tests/check.py

It does what GitHub does, in groups at the same time, and visits the windows once more as slowly
as the machines of GitHub. A test that only passes on a fast PC fails here first. The real
solutions are left out: they change Windows, so they only run on GitHub.
"""

import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).parents[1]
WINDOW = "tests/test_window.py"
GROUPS = 4
SLOW = "0.1"  # Seconds that each answer of the program takes. See ``window_walk.be_slow``.


def main() -> int:
    python = [sys.executable, "-m"]
    test = [*python, "pytest", "-q", "-p", "no:cacheprovider"]
    others = sorted(f"tests/{path.name}" for path in (ROOT / "tests").glob("test_*.py"))
    others.remove(WINDOW)
    work = {
        "style": [*python, "ruff", "check", "."],
        "format": [*python, "ruff", "format", "--check", "."],
        "window": [*test, WINDOW],
        "slow window": [*test, WINDOW],
        **{f"group {n + 1}": [*test, *others[n::GROUPS]] for n in range(GROUPS)},
    }
    with tempfile.TemporaryDirectory() as folder:
        running = {}
        for name, command in work.items():
            slow = {"CRUZDIAG_SLOW": SLOW} if name == "slow window" else {}
            with (Path(folder) / name).open("wb") as output:
                running[name] = subprocess.Popen(
                    command, cwd=ROOT, env=os.environ | slow, stdout=output, stderr=output
                )
        failed, passed = [], 0
        for name, process in running.items():
            code = process.wait()
            text = (Path(folder) / name).read_text("utf-8", "replace")
            print(f"{'FAILED' if code else 'ok':7}{name}: {(text.splitlines() or [''])[-1]}")
            if code:
                failed.append((name, text))
            elif name != "slow window" and (found := re.search(r"(\d+) passed", text)):
                passed += int(found[1])
    for name, text in failed:
        print(f"\n===== {name}\n{text[-6000:]}")
    print("\nDo not upload it yet." if failed else f"\nReady to upload. {passed} tests passed.")
    return bool(failed)


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")
    sys.exit(main())
