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
from cruzdiag.model import LEVELS, MODES, PUBLIC_IPS, Limits

THEMES = ("dark", "light")
DNS_SERVERS = PUBLIC_IPS
MAX_SERVERS, MAX_SITES = 3, 5
NOTICE = 3  # Goes up when the first notice says something new, so it is shown again.
SAVING = threading.Lock()
TEST_OPTIONS = {"dns_servers", "test_sites", "limits"}
INVALID = (ValueError, TypeError, AttributeError, RecursionError)
# These stay on each PC: the consent of its user, and a path that may have a name.
# And a file from outside must not turn the solutions on.
OWN = {"accepted", "notice", "reports_folder", "solutions"}
SOLUTIONS = ("on", "practice", "off")
LARGEST = 64 * 1024  # Bytes of a file to import. A real one has less than 2 KB.
UNREADABLE = (OSError, *INVALID)  # Missing or damaged.


@dataclass
class Settings:
    """Values the user can change."""

    language: str = DEFAULT_LANGUAGE
    theme: str = "dark"
    accepted: bool = False
    reports_folder: str = ""  # Technician only. Empty means the default folder.
    # Technician only too: the client edition does not use them.
    level: str = "basic"
    mode: str = "quick"
    dns_servers: list[str] = field(default_factory=lambda: list(DNS_SERVERS))
    test_sites: list[str] = field(default_factory=list)
    limits: dict[str, list[int]] = field(default_factory=dict)  # Only the changed ones.
    notice: int = 0  # The last one that was accepted.
    solutions: str = "on"  # Technician only. Each one still needs a confirmation.

    _known = None  # What this program last read or saved. It is not an option.
    _reset_pending = False

    def is_valid(self) -> bool:
        return (
            self.language in LANGUAGES
            and self.theme in THEMES
            and self.level in LEVELS
            and self.mode in MODES
            and self.solutions in SOLUTIONS
            and isinstance(self.accepted, bool)
            and type(self.notice) is int
            and isinstance(self.reports_folder, str)
            and "\0" not in self.reports_folder
            and (not self.reports_folder or Path(self.reports_folder).is_absolute())
            and self._valid_tests()
        )

    @property
    def agreed(self) -> bool:
        return self.accepted and self.notice >= NOTICE

    def agree(self) -> None:
        self.accepted, self.notice = True, NOTICE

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
        except INVALID:
            return False


def limits(settings: Settings) -> Limits:
    """The default limits with the technician's changes. Raises ValueError if they are wrong."""
    return Limits(**{name: tuple(values) for name, values in settings.limits.items()})


def reset_tests(settings: Settings) -> None:
    """The default limits and DNS servers, and no sites."""
    with SAVING:
        settings.dns_servers, settings.test_sites, settings.limits = list(DNS_SERVERS), [], {}
        # Even defaults that already show in this window must replace changes on disk.
        settings._reset_pending = True


def clean_server(text: str) -> str:
    """The IP address of a DNS server, or ValueError. A name would need the DNS that failed."""
    address = ipaddress.ip_address(text.strip())
    if address.is_unspecified or address.is_multicast or "%" in text or address.is_reserved:
        raise ValueError(text)
    return str(address)


def clean_site(text: str) -> str:
    """A web address without passwords, or ValueError. Without "http" it is a secure page."""
    text = text.strip()
    if any(ord(char) < 32 for char in text):
        raise ValueError("Invalid web address")
    parts = urlsplit(text if "://" in text else f"https://{text}")
    if parts.scheme not in ("http", "https") or "@" in parts.netloc or parts.query:
        raise ValueError(text)
    host = (parts.hostname or "").encode("idna").decode()
    if not re.fullmatch(r"[a-z0-9]([a-z0-9.-]*[a-z0-9])?", host):
        raise ValueError(text)
    if (
        parts.port == 0
        or parts.netloc.endswith(":")
        or len(host) > 253
        or any(
            not label or label.startswith("-") or label.endswith("-") for label in host.split(".")
        )
    ):
        raise ValueError("Invalid web address")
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
    trial = folder / f".cruzdiag-{os.getpid()}-{threading.get_ident()}.tmp"
    trial.touch(exist_ok=False)
    trial.unlink()


def load(path: Path) -> tuple[Settings, bool]:
    """Return the settings and whether a damaged file was replaced by defaults.

    Options this version does not know are ignored. A damaged file is copied first, because the
    next save replaces it.
    """
    settings, damaged = Settings(), False
    try:
        # Windows can refuse a replacement while a reader has the file open.
        with storage.locked(path, "settings"):
            try:
                settings = _read(path)
            except INVALID:
                with contextlib.suppress(OSError):  # The program must still open.
                    shutil.copyfile(path, damaged_copy(path))
                raise
    except FileNotFoundError:
        pass
    except UNREADABLE as error:
        damaged = True
        log.warning("%s not read: %s", path.name, storage.kind(error))
    settings._known = asdict(settings)
    return settings, damaged


def _read(path: Path) -> Settings:
    data = json.loads(path.read_text(encoding="utf-8"))
    known = {field.name for field in fields(Settings)}
    settings = Settings(**{key: value for key, value in data.items() if key in known})
    if not settings.is_valid():
        raise ValueError("A value is not valid")
    return settings


def export(settings: Settings) -> str:
    """The options to take to another PC."""
    options = {key: value for key, value in asdict(settings).items() if key not in OWN}
    return json.dumps({"cruzdiag_settings": 1, **options}, indent=2)


def take(settings: Settings, path: Path) -> None:
    """Change ``settings`` to the ones of an exported file, all or none.

    Raises OSError, or ValueError if the file is something else. What the file does not have
    stays as it was.
    """
    with path.open("rb") as file:
        raw = file.read(LARGEST + 1)
    try:
        data = json.loads(raw.decode("utf-8")) if len(raw) <= LARGEST else None
        if not isinstance(data, dict) or data.get("cruzdiag_settings") != 1:
            raise ValueError("Not a settings file")
        names = {field.name for field in fields(Settings)} - OWN
        new = Settings(**(asdict(settings) | {k: v for k, v in data.items() if k in names}))
        if not new.is_valid():
            raise ValueError("A value is not valid")
    except INVALID as error:
        raise ValueError("Not a settings file") from error
    for name in names:
        setattr(settings, name, getattr(new, name))


def damaged_copy(path: Path) -> Path:
    return path.with_name(f"{path.stem}.damaged{path.suffix}")


def save(settings: Settings, path: Path) -> None:
    """Write the options this program changed, and keep the ones another open one changed.

    One at a time: the window may ask for the next one before this one ends.
    """
    with SAVING, storage.locked(path, "settings"):
        own = asdict(settings)
        data = _merge(settings, own, path)
        storage.replace(path, json.dumps(data, indent=2))
        settings._known = own
        settings._reset_pending = False


def choose(settings: Settings, name: str, value: object) -> None:
    """Change one option. ``follow`` never reads the file in the middle of it."""
    with SAVING:
        setattr(settings, name, value)


def follow(settings: Settings, path: Path, name: str) -> None:
    """Take what another open CruzDiag saved in ``name``.

    A choice of this one that could not be saved stays, and so does everything if the file
    cannot be read.
    """
    with SAVING:
        known = settings._known
        if known is None or getattr(settings, name) != known[name]:
            return
        try:
            with storage.locked(path, "settings"):
                known[name] = getattr(_read(path), name)
        except FileNotFoundError:
            return
        except UNREADABLE as error:
            log.warning("%s not read: %s", path.name, storage.kind(error))
            return
        setattr(settings, name, known[name])


def _merge(settings: Settings, own: dict, path: Path) -> dict:
    """Apply local edits to the latest file without changing what the window displays."""
    known = settings._known
    if known is None:
        return own
    try:
        saved = asdict(_read(path))
    except (FileNotFoundError, *INVALID):
        return own
    except OSError as error:
        log.warning("%s not read: %s", path.name, storage.kind(error))
        raise  # Never overwrite another program's changes after a transient read failure.
    for name, value in own.items():
        if settings._reset_pending and name in TEST_OPTIONS:
            saved[name] = value
        elif name == "limits":
            previous = known[name]
            for key in previous.keys() - value.keys():
                saved[name].pop(key, None)
            for key, pair in value.items():
                if pair != previous.get(key):
                    saved[name][key] = pair
        elif value != known[name]:
            saved[name] = value
    return saved
