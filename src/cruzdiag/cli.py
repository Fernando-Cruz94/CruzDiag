"""Technician terminal. The client edition does not include this module."""

import sys
import time
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console, Group
from rich.live import Live
from rich.table import Table
from rich.text import Text

from cruzdiag import __version__, crash, i18n, report, scan, settings

# The other symptoms still give sample data, which a technician could take for real.
SYMPTOM = "no_internet"
COLORS = {"ok": "green", "warning": "yellow", "critical": "red"}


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

    @cli.command("scan", help=texts["tech.scan_help"])
    def run_scan(
        save: Annotated[bool, typer.Option("--save", help=texts["tech.save_help"])] = False,
    ) -> None:
        say(texts[f"symptom.{SYMPTOM}"], "bold")
        seconds = scan.estimate_seconds(SYMPTOM)
        say(f"{texts['choose.time'].format(seconds=seconds)}. {texts['choose.safe']}")
        say(texts["tech.stop"] + "\n")
        session = scan.ScanSession(SYMPTOM, record=crash.CrashLog(path.parent).record)
        follow(session)
        result = session.result
        say("")
        summarize(result)
        if save:
            save_report(result)
        if not result.complete:
            raise typer.Exit(1)

    def follow(session: scan.ScanSession) -> None:
        """Show the results as they arrive. Ctrl+C stops the scan and keeps what is done."""
        # The table is drawn again each time because a later check may correct an earlier one.
        console = Console()
        with Live(console=console, auto_refresh=False, transient=True) as live:
            try:
                while (progress := session.progress())["running"]:
                    left = texts["scanning.left"].format(seconds=progress["seconds_left"])
                    doing = Text(f"{texts['doing.' + progress['current']]} {left}", "dim")
                    live.update(Group(table(session.result), doing), refresh=True)
                    time.sleep(0.2)
            except KeyboardInterrupt:
                session.cancel()
        console.print(table(session.result))

    def table(result: scan.ScanResult) -> Table:
        grid = Table.grid(padding=(0, 3, 0, 0))
        for check in list(result.checks):
            # Text keeps "[hidden]" as it is; a plain string would be read as a style.
            grid.add_row(
                Text(texts[f"check.{check.name}"]),
                Text(texts[f"status.{check.status}"], COLORS.get(check.status, "dim")),
                Text(texts[f"data.{check.data}"].format(**check.values)),
            )
        return grid

    def summarize(result: scan.ScanResult) -> None:
        if result.complete:
            found = result.count("warning") + result.count("critical")
            key = {0: "done.none", 1: "done.one"}.get(found, "done.many")
            say(texts[key].format(n=found), "yellow" if found else "")
            if skipped := result.count("skipped"):
                say(texts["done.skipped"].format(n=skipped), "yellow")
        else:
            count = texts["incomplete.count"].format(done=len(result.checks), total=result.total)
            say(f"{texts['incomplete.title']}. {count}", "yellow")
        if result.problems:
            stopped = any(problem.step == "scan" for problem in result.problems)
            say("\n" + texts["failure.title_scan" if stopped else "failure.title_check"], "red")
            say(crash.as_text(result.problems, texts))
            for reason in {problem.write_error for problem in result.problems} - {""}:
                say(texts["failure.not_written"].format(reason=reason), "red")

    def save_report(result: scan.ScanResult) -> None:
        html = report.render(result, texts, current.language)
        try:
            saved = report.save(html, result, settings.reports_folder(current))
        except OSError as error:
            raise stop("done.save_error", reason=crash.reason(error)) from None
        say(texts["done.saved"].format(path=saved), "green")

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
