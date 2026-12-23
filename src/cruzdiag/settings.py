"""User settings, stored as JSON in the user's folder."""

import contextlib
import ipaddress
import json
import os
import re
import shutil
import threading
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from platformdirs import user_config_path, user_documents_path

from cruzdiag import storage
from cruzdiag.crash import log
from cruzdiag.i18n import DEFAULT_LANGUAGE, LANGUAGES
from cruzdiag.model import Limits

THEMES = ("dark", "light")
LEVELS = ("basic", "advanced")
DNS_SERVERS = ("1.1.1.1", "8.8.8.8")  # Cloudflare and Google.
MAX_SERVERS, MAX_SITES = 3, 5
SAVING = threading.Lock()
UNREADABLE = (OSError, ValueError, TypeError, AttributeError)  # Missing or damaged.


@dataclass
class Settings:
    """Values the user can change."""

    language: str = DEFAULT_LANGUAGE
    theme: str = "dark"
    accepted: bool = False
    reports_folder: str = ""  # Technician only. Empty means the default folder.
    # Technician only too: the client edition does not use them.
    level: str = "basic"
    dns_servers: list[str] = field(default_factory=lambda: list(DNS_SERVERS))
    test_sites: list[str] = field(default_factory=list)
    limits: dict[str, list[int]] = field(default_factory=dict)  # Only the changed ones.

    _known = None  # What this program last read or saved. It is not an option.

    def is_valid(self) -> bool:
        return (
            self.language in LANGUAGES
            and self.theme in THEMES
            and self.level in LEVELS
            and isinstance(self.accepted, bool)
            and isinstance(self.reports_folder, str)
            and self._valid_tests()
        )

    def _valid_tests(self) -> bool:
        try:
            limits(self)
            return (
                isinstance(self.dns_servers, list)
                and isinstance(self.test_sites, list)
                and 1 <= len(self.dns_servers) <= MAX_SERVERS
                and len(self.test_sites) <= MAX_SITES
                and self.dns_servers == [clean_server(text) for text in self.dns_servers]
                and self.test_sites == [clean_site(text) for text in self.test_sites]
            )
        except (ValueError, TypeError, AttributeError):
            return False


def limits(settings: Settings) -> Limits:
    """The default limits with the technician's changes. Raises ValueError if they are wrong."""
    return Limits(**{name: tuple(values) for name, values in settings.limits.items()})


def reset_tests(settings: Settings) -> None:
    """The default limits and DNS servers, and no sites."""
    settings.dns_servers, settings.test_sites, settings.limits = list(DNS_SERVERS), [], {}


def clean_server(text: str) -> str:
    """The IP address of a DNS server, or ValueError. A name would need the DNS that failed."""
    address = ipaddress.ip_address(text.strip())
    if address.is_unspecified or address.is_multicast or "%" in text or address.is_reserved:
        raise ValueError(text)
    return str(address)


def clean_site(text: str) -> str:
    """A web address without passwords, or ValueError. Without "http" it is a secure page."""
    text = text.strip()
    parts = urlsplit(text if "://" in text else f"https://{text}")
    if parts.scheme not in ("http", "https") or "@" in parts.netloc or parts.query:
        raise ValueError(text)
    host = (parts.hostname or "").encode("idna").decode()
    if not re.fullmatch(r"[a-z0-9]([a-z0-9.-]*[a-z0-9])?", host):
        raise ValueError(text)
    port = f":{parts.port}" if parts.port else ""
    # The address is also shown inside a command to copy, so odd signs are written as codes.
    return f"{parts.scheme}://{host}{port}{quote(unquote(parts.path))}"


def default_path() -> Path:
    return user_config_path("CruzDiag", appauthor=False) / "settings.json"


def default_reports_folder() -> Path:
    return user_documents_path() / "CruzDiag"


def reports_folder(settings: Settings) -> Path:
    """The technician's folder. The client edition always uses the default one."""
    return Path(settings.reports_folder) if settings.reports_folder else default_reports_folder()


def prepare_folder(folder: Path) -> None:
    """Create the folder and check that files can be written there, or raise OSError."""
    folder.mkdir(parents=True, exist_ok=True)
    trial = folder / f".cruzdiag-{os.getpid()}.tmp"
    trial.touch(exist_ok=False)
    trial.unlink()


def load(path: Path) -> tuple[Settings, bool]:
    """Return the settings and whether a damaged file was replaced by defaults.

    Options this version does not know are ignored. A damaged file is copied first, because the
    next save replaces it.
    """
    settings, damaged = Settings(), False
    try:
        settings = _read(path)
    except FileNotFoundError:
        pass
    except UNREADABLE as error:
        damaged = True
        log.warning("%s not read: %s", path.name, storage.kind(error))
        with contextlib.suppress(OSError):  # Without a copy, the program must still open.
            shutil.copyfile(path, damaged_copy(path))
    settings._known = asdict(settings)
    return settings, damaged


def _read(path: Path) -> Settings:
    data = json.loads(path.read_text(encoding="utf-8"))
    known = {field.name for field in fields(Settings)}
    settings = Settings(**{key: value for key, value in data.items() if key in known})
    if not settings.is_valid():
        raise ValueError("A value is not valid")
    return settings


def damaged_copy(path: Path) -> Path:
    return path.with_name(f"{path.stem}.damaged{path.suffix}")


def save(settings: Settings, path: Path) -> None:
    """Write the options this program changed, and keep the ones another open one changed.

    One at a time: the window may ask for the next one before this one ends.
    """
    with SAVING:
        own = asdict(settings)
        data = own | _changed_by_others(own, settings._known, path)
        storage.replace(path, json.dumps(data, indent=2))
        settings._known = own


def _changed_by_others(own: dict, known: dict | None, path: Path) -> dict:
    """Options of the file that this program did not touch. They are seen when it opens again."""
    if known is None:
        return {}
    try:
        saved = asdict(_read(path))
    except UNREADABLE:
        return {}
    return {name: value for name, value in saved.items() if own[name] == known[name]}
