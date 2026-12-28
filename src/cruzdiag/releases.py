"""Is there a newer version? Only when the technician asks. Technician only.

It reads one public page of GitHub and sends nothing about the PC. It never downloads a version:
the technician opens the page and decides.
"""

import http.client
import json
import re
import urllib.error
import urllib.request

from cruzdiag import __version__
from cruzdiag.crash import log

LATEST = "https://api.github.com/repos/Fernando-Cruz94/CruzDiag/releases/latest"
PAGE = "https://github.com/Fernando-Cruz94/CruzDiag/releases"
WAIT = 10
LARGEST = 1024 * 1024


def _numbers(version: str) -> tuple[int, ...]:
    found = re.fullmatch(r"v?(\d{1,4})\.(\d{1,4})\.(\d{1,4})", version)
    if not found:
        raise ValueError("Unknown version")
    return tuple(map(int, found.groups()))


def look() -> tuple[str, str]:
    """(answer, version). The answer is new, current, none or failed."""
    request = urllib.request.Request(LATEST, headers={"User-Agent": "CruzDiag"})
    try:
        with urllib.request.urlopen(request, timeout=WAIT) as page:
            latest = json.loads(page.read(LARGEST))["tag_name"]
        newer = _numbers(latest) > _numbers(__version__)
        answer = ("new" if newer else "current", latest.removeprefix("v"))
    except urllib.error.HTTPError as error:
        # GitHub answers 404 while there is nothing published.
        answer = ("none" if error.code == 404 else "failed", "")
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException):
        answer = ("failed", "")
    log.info("newer version: %s", answer[0])
    return answer
