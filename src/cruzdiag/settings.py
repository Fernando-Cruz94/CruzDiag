"""User settings, stored as JSON in the user's folder."""

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

from platformdirs import user_config_path, user_documents_path

from cruzdiag.i18n import DEFAULT_LANGUAGE, LANGUAGES

THEMES = ("dark", "light")


@dataclass
class Settings:
    """Values the user can change."""

    language: str = DEFAULT_LANGUAGE
    theme: str = "dark"
    accepted: bool = False
    reports_folder: str = ""  # Technician only. Empty means the default folder.

    def is_valid(self) -> bool:
        return (
            self.language in LANGUAGES
            and self.theme in THEMES
            and isinstance(self.accepted, bool)
            and isinstance(self.reports_folder, str)
        )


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
    """Return the settings and whether a damaged file was replaced by defaults."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        settings = Settings(**data)
        if settings.is_valid():
            return settings, False
    except FileNotFoundError:
        return Settings(), False
    except (OSError, ValueError, TypeError):
        pass
    return Settings(), True


def save(settings: Settings, path: Path) -> None:
    """Write through a temporary file, so a failure never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(asdict(settings), indent=2), encoding="utf-8")
    os.replace(temporary, path)
