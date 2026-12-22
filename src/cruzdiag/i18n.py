"""Text catalogs. Every visible text comes from ``locales/<language>.toml``."""

import tomllib
from importlib.resources import files

LANGUAGES = {"en": "English", "es": "Español"}
DEFAULT_LANGUAGE = "en"


def load(language: str) -> dict[str, str]:
    """Return the catalog as a flat ``section.key`` dictionary."""
    if language not in LANGUAGES:
        raise ValueError(f"Unknown language: {language}")
    raw = files("cruzdiag").joinpath("locales", f"{language}.toml").read_text(encoding="utf-8")
    return {
        f"{section}.{key}": text
        for section, texts in tomllib.loads(raw).items()
        for key, text in texts.items()
    }
