"""Options of ``cruzdiag-tech settings``. Each one is checked before anything is saved.

Technician only: the client edition does not include this module.
"""

from dataclasses import fields
from datetime import date
from pathlib import Path

from cruzdiag import __version__, crash, i18n, settings, storage
from cruzdiag.cli_screen import Screen
from cruzdiag.model import Limits
from cruzdiag.settings import Settings

# Names of the limits, as they are written in the terminal.
LIMITS = {field.name: field.name.replace("_", "-") for field in fields(Limits)}


def change_servers(screen: Screen, current: Settings, servers: list[str]) -> None:
    cleaned = []
    for text in servers:
        try:
            cleaned.append(settings.clean_server(text))
        except ValueError:
            raise screen.stop("tech.bad_server", value=text) from None
    if len(set(cleaned)) > settings.MAX_SERVERS:
        raise screen.stop("tech.many_servers", n=settings.MAX_SERVERS)
    if cleaned:
        current.dns_servers = list(dict.fromkeys(cleaned))


def change_sites(screen: Screen, current: Settings, add: list[str], remove: list[str]) -> None:
    sites = dict.fromkeys(current.test_sites)
    for text in [*remove, *add]:
        try:
            site = settings.clean_site(text)
        except ValueError:
            # These signs can come with a password or a key, so the text is not repeated.
            shown = crash.HIDDEN if set(text) & set("@?#=") else text
            raise screen.stop("tech.bad_site", value=shown) from None
        if text in add:
            sites[site] = None
        elif site in sites:
            del sites[site]
        else:
            raise screen.stop("tech.unknown_site", value=site)
    if len(sites) > settings.MAX_SITES:
        raise screen.stop("tech.many_sites", n=settings.MAX_SITES)
    current.test_sites = list(sites)


def change_limits(screen: Screen, current: Settings, new: list[str]) -> None:
    for text in new:
        name, _, values = text.partition("=")
        name = name.strip().replace("-", "_")
        if name not in LIMITS:
            raise screen.stop("tech.unknown_limit", value=name, names=", ".join(LIMITS.values()))
        try:
            current.limits[name] = [int(value) for value in values.split(",")]
            settings.limits(current)
        except ValueError:
            order = "tech.bad_limit_disk" if name.startswith("disk") else "tech.bad_limit"
            raise screen.stop(order, value=text, name=LIMITS[name]) from None


def export(screen: Screen, current: Settings) -> None:
    folder, stem = settings.reports_folder(current), f"CruzDiag-settings-{date.today():%Y-%m-%d}"
    try:
        saved = storage.save_new(settings.export(current), folder, stem, ".json")
    except OSError as error:
        raise screen.stop("done.save_error", reason=crash.reason(error)) from None
    screen.say(screen.texts["options.exported"].format(path=saved), "green")


def take(screen: Screen, current: Settings, file: Path, path: Path) -> None:
    try:
        settings.take(current, file)
    except OSError as error:
        raise screen.stop("options.import_error", reason=crash.reason(error)) from None
    except ValueError:
        raise screen.stop("options.not_settings") from None
    try:
        settings.save(current, path)
    except OSError as error:
        raise screen.stop("tech.not_saved", reason=crash.reason(error)) from None
    screen.say(screen.texts["options.imported"], "green")


def show(screen: Screen, current: Settings, path: Path) -> None:
    folder = str(settings.reports_folder(current))
    if not current.reports_folder:
        folder += f" ({screen.texts['tech.default']})"
    rows = (
        ("settings.language", i18n.LANGUAGES[current.language]),
        ("tech.theme", screen.texts[f"tech.{current.theme}"]),
        ("home.level", screen.texts[f"home.{current.level}"]),
        ("tech.reports_folder", folder),
        ("tech.dns_servers", ", ".join(current.dns_servers)),
        ("tech.test_sites", ", ".join(current.test_sites) or screen.texts["tech.no_sites"]),
        *_limit_rows(screen, current),
        ("tech.settings_file", str(path)),
        ("settings.version", __version__),
    )
    width = max(len(screen.texts[key]) for key, _ in rows) + 2
    for key, value in rows:
        screen.say(f"{screen.texts[key]:<{width}}{value}")


def _limit_rows(screen: Screen, current: Settings) -> list[tuple[str, str]]:
    values = vars(settings.limits(current))
    return [
        (
            f"tech.limit_{name}",
            screen.texts["tech.limit_values"].format(warning=pair[0], critical=pair[1]),
        )
        for name, pair in values.items()
    ]
