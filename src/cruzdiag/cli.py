"""Technician terminal. The client edition does not include this module."""

import sys
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from cruzdiag import __version__, crash, i18n, settings


def build(path: Path) -> typer.Typer:
    """Commands with their texts in the language of the settings at ``path``."""
    current, restored = settings.load(path)
    texts = i18n.load(current.language)
    cli = typer.Typer(
        help=texts["tech.help"],
        no_args_is_help=True,
        add_completion=False,
        pretty_exceptions_enable=False,
    )

    def say(text: str, style: str = "") -> None:
        # Paths are shown as they are: no markup and no line breaks inside.
        Console().print(text, style=style, markup=False, highlight=False, soft_wrap=True)

    def stop(key: str, **values: str) -> typer.Exit:
        say(texts[key].format(**values), "red")
        return typer.Exit(1)

    @cli.callback()
    def start() -> None:
        if restored:
            say(texts["settings.restored"], "yellow")

    @cli.command("settings", help=texts["tech.settings_help"])
    def show_or_change(
        reports_folder: Annotated[
            str | None, typer.Option("--reports-folder", help=texts["tech.folder_help"])
        ] = None,
        reset: Annotated[
            bool, typer.Option("--reset-reports-folder", help=texts["tech.reset_help"])
        ] = False,
    ) -> None:
        if reports_folder is not None and reset:
            raise stop("tech.both")
        if reports_folder is None and not reset:
            show()
            return
        if reports_folder is not None:
            folder = Path(reports_folder)
            if not folder.is_absolute():
                raise stop("tech.not_full")
            try:
                settings.prepare_folder(folder)
            except (OSError, ValueError) as error:
                raise stop("tech.folder_error", reason=crash.reason(error)) from None
        current.reports_folder = "" if reset else str(folder)
        try:
            settings.save(current, path)
        except OSError as error:
            raise stop("tech.not_saved", reason=crash.reason(error)) from None
        say(texts["tech.folder_saved"].format(folder=settings.reports_folder(current)), "green")

    def show() -> None:
        folder = str(settings.reports_folder(current))
        if not current.reports_folder:
            folder += f" ({texts['tech.default']})"
        rows = (
            ("settings.language", i18n.LANGUAGES[current.language]),
            ("tech.theme", texts[f"tech.{current.theme}"]),
            ("tech.reports_folder", folder),
            ("tech.settings_file", str(path)),
            ("settings.version", __version__),
        )
        width = max(len(texts[key]) for key, _ in rows) + 2
        for key, value in rows:
            say(f"{texts[key]:<{width}}{value}")

    return cli


def main() -> None:
    crash.start_log(crash.default_folder())
    path = settings.default_path()
    try:
        # A name the terminal cannot draw must not stop the program.
        sys.stdout.reconfigure(errors="replace")
        build(path)()
    except Exception as error:
        problem = crash.CrashLog(crash.default_folder()).record(error, "terminal")
        texts = i18n.load(settings.load(path)[0].language)
        print(texts["failure.lead"], crash.as_text([problem], texts), sep="\n\n")
        if problem.write_error:
            print(texts["failure.not_written"].format(reason=problem.write_error))
        sys.exit(1)
