"""Text catalogs. Every visible text comes from ``locales/<language>.toml``.

The texts of the technician are apart, in ``locales/tech``, so the client edition can leave
them out.
"""

import tomllib
from functools import cache
from importlib.resources import files

LANGUAGES = {"en": "English", "es": "Español"}
DEFAULT_LANGUAGE = "en"


def load(language: str, technician: bool = False) -> dict[str, str]:
    """Return the catalog as a flat ``section.key`` dictionary."""
    if language not in LANGUAGES:
        raise ValueError(f"Unknown language: {language}")
    texts = _read(f"{language}.toml")
    return texts | _read("tech", f"{language}.toml") if technician else texts.copy()


@cache
def _read(*path: str) -> dict[str, str]:
    raw = files("cruzdiag").joinpath("locales", *path).read_text(encoding="utf-8")
    return {
        f"{section}.{key}": text
        for section, texts in tomllib.loads(raw).items()
        for key, text in texts.items()
    }
