"""Technician terminal. Without a command it opens the window.

The client edition does not include this module.
"""

import errno
import os
import stat
import sys
from collections.abc import Sequence
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from cruzdiag import (
    cli_settings,
    closings,
    crash,
    device,
    explain,
    i18n,
    identity,
    last_report,
    processes,
    report,
    scan,
    settings,
    tech,
)
from cruzdiag.cli_screen import Screen, watch
from cruzdiag.model import LEVELS, MODES


def options(name: str, keys: Sequence[str]) -> type[StrEnum]:
    """The choices of an option, written as in the terminal: "slow_pc" is "slow-pc"."""
    return StrEnum(name, {key.upper(): key.replace("_", "-") for key in keys})


Symptom = options("Symptom", (*tech.SYMPTOMS, "full"))
Level = options("Level", LEVELS)
Mode = options("Mode", MODES)


def build(path: Path) -> typer.Typer:
    """Commands with their texts in the language of the settings at ``path``."""
    current, restored = settings.load(path)
    texts = i18n.load(current.language, technician=True)
    saved_level, saved_mode = Level(current.level), Mode(current.mode)
    cli = typer.Typer(
        help=texts["tech.help"],
        add_completion=False,
        pretty_exceptions_enable=False,
    )
    screen = Screen(texts)
    say, stop = screen.say, screen.stop

    @cli.callback(invoke_without_command=True)
    def start(context: typer.Context) -> None:
        if restored:
            say(texts["settings.restored"], "yellow")
        if context.invoked_subcommand is None:
            raise typer.Exit(tech.open_window(path))

    @cli.command("settings", help=texts["tech.settings_help"])
    def show_or_change(
        reports_folder: Annotated[
            str | None, typer.Option("--reports-folder", help=texts["tech.folder_help"])
        ] = None,
        reset: Annotated[
            bool, typer.Option("--reset-reports-folder", help=texts["tech.reset_help"])
        ] = False,
        dns_servers: Annotated[
            list[str] | None, typer.Option("--dns-server", help=texts["tech.dns_help"])
        ] = None,
        add_sites: Annotated[
            list[str] | None, typer.Option("--add-site", help=texts["tech.add_site_help"])
        ] = None,
        remove_sites: Annotated[
            list[str] | None, typer.Option("--remove-site", help=texts["tech.remove_site_help"])
        ] = None,
        new_limits: Annotated[
            list[str] | None, typer.Option("--limit", help=texts["tech.limit_help"])
        ] = None,
        reset_tests: Annotated[
            bool, typer.Option("--reset-tests", help=texts["tech.reset_tests_help"])
        ] = False,
    ) -> None:
        tests = dns_servers or add_sites or remove_sites or new_limits
        if reset_tests and tests:
            raise stop("tech.both_tests")
        if reports_folder is not None and reset:
            raise stop("tech.both")
        if reports_folder is None and not (reset or reset_tests or tests):
            cli_settings.show(screen, current, path)
            return
        # Everything is checked before the folder, which is created on the disk.
        if reset_tests:
            settings.reset_tests(current)
        cli_settings.change_servers(screen, current, dns_servers or [])
        cli_settings.change_sites(screen, current, add_sites or [], remove_sites or [])
        cli_settings.change_limits(screen, current, new_limits or [])
        if reports_folder is not None:
            folder = Path(reports_folder)
            if not folder.is_absolute():
                raise stop("tech.not_full")
            try:
                settings.prepare_folder(folder)
            except (OSError, ValueError) as error:
                raise stop("tech.folder_error", reason=crash.reason(error)) from None
            current.reports_folder = str(folder)
        if reset:
            current.reports_folder = ""
        try:
            settings.save(current, path)
        except OSError as error:
            raise stop("tech.not_saved", reason=crash.reason(error)) from None
        if reset or reports_folder is not None:
            folder = settings.reports_folder(current)
            say(texts["tech.folder_saved"].format(folder=folder), "green")
        if tests or reset_tests:
            say(texts["tech.tests_saved"] + "\n", "green")
            cli_settings.show(screen, current, path)

    @cli.command("scan", help=texts["tech.scan_help"])
    def run_scan(
        symptom: Annotated[
            Symptom, typer.Argument(help=texts["tech.symptom_help"], show_default=True)
        ] = Symptom.NO_INTERNET,
        save: Annotated[bool, typer.Option("--save", help=texts["tech.save_help"])] = False,
        hide_names: Annotated[
            bool, typer.Option("--hide-names", help=texts["tech.hide_names_help"])
        ] = False,
        level: Annotated[
            Level, typer.Option("--level", help=texts["tech.level_help"], show_default=True)
        ] = saved_level,
        mode: Annotated[
            Mode, typer.Option("--mode", help=texts["tech.mode_help"], show_default=True)
        ] = saved_mode,
    ) -> None:
        name = symptom.replace("-", "_")
        who = identity.read()
        if hide_names:
            who = who.without_names()
        say(last_report.heading(name, texts), "bold")
        say("\n".join(f"{label}: {value}" for label, value in who.lines(texts)))
        steps = tech.plan(name, level=level, mode=mode)
        sites = current.test_sites if "web" in {step.name for step in steps} else []
        seconds = scan.seconds(steps) + bool(sites)
        total = texts["scan.total"].format(n=len(steps), time=screen.duration(seconds))
        say(f"{total} {texts['choose.safe']}")
        if mode is Mode.DEEP:
            say(texts["scan.deep_note"], "yellow")
            if level is Level.BASIC:
                say(texts["scan.deep_basic"], "yellow")
        say(texts["tech.stop"] + "\n")
        usage = processes.Usage() if name in ("slow_pc", "full") else None
        session = scan.ScanSession(
            name, steps, crash.CrashLog(path.parent).record, settings.limits(current), mode.value
        )
        screen.follow(session)
        result = session.result
        with Console().status("") as status:
            found = explain.explain(
                result,
                current.dns_servers,
                sites,
                lambda key: status.update(texts[key]),
                session.facts,
            )
        if found.sites:
            screen.show_sites(found.sites)
        say("")
        screen.summarize(result, found.closed)
        if found.servers:
            screen.show_servers(found.servers)
        screen.show_cause(result, found)
        failed = [(str(count), name) for name, count in closings.programs(session.facts)]
        screen.show_list("tech.closings", failed, "tech.closings_note")
        screen.show_windows(session.facts)
        if usage and result.complete:
            screen.show_programs(usage)
            screen.show_startup(session.facts)
        screen.show_care(found)
        if save:
            save_report(result, who)
        if not result.complete:
            raise typer.Exit(1)

    @cli.command("device", help=texts["tech.device_help"])
    def show_device(
        personal: Annotated[
            bool, typer.Option("--show-personal", help=texts["tech.personal_help"])
        ] = False,
        level: Annotated[
            Level, typer.Option("--level", help=texts["tech.level_help"])
        ] = saved_level,
    ) -> None:
        console = Console()
        with console.status("") as status:
            sheet = device.read(
                personal,
                crash.CrashLog(path.parent).record,
                lambda name: status.update(texts["device.reading"].format(name=texts[name])),
                settings.limits(current),
            )
        say(texts["device.title"], "bold")
        say(texts["device.taken"].format(date=f"{sheet.taken_at:%Y-%m-%d %H:%M}") + "\n")
        screen.show_facts(sheet.facts)
        problems = sheet.problems
        if level is Level.ADVANCED:
            problems = problems + show_advanced()
        if personal:
            say(f"\n{texts['device.personal_shown']}", "yellow")
        else:
            say(f"\n{texts['device.personal_hidden']}", "dim")
        screen.show_problems(problems)

    def show_advanced() -> list[crash.Problem]:
        """The advanced part of the sheet, when it is complete. Ctrl+C stops it."""
        session = device.start_advanced(
            crash.CrashLog(path.parent).record, settings.limits(current)
        )
        with Console().status("") as status:

            def draw(progress: dict) -> None:
                name = texts["check." + progress["current"]]
                reading = texts["device.reading"].format(name=name)
                status.update(f"{reading} {screen.left(progress)}")

            watch(session, draw)
        for title, facts in device.advanced(session):
            say(f"\n{texts[title]}", "bold")
            screen.show_facts(facts)
        return session.result.problems

    def save_report(result: scan.ScanResult, who: identity.Identity) -> None:
        html = report.render(
            result, texts, current.language, who, last_report.heading(result.symptom, texts)
        )
        try:
            saved = report.save(html, result, settings.reports_folder(current), who)
        except OSError as error:
            raise stop("done.save_error", reason=crash.reason(error)) from None
        last_report.remember(result, saved, path.parent)
        say(texts["done.saved"].format(path=saved), "green")

    return cli


def output_closed(error: OSError) -> bool:
    """Windows can report EINVAL when the reader of a pipe exits early."""
    if error.errno not in (errno.EPIPE, errno.EINVAL):
        return False
    try:
        if not stat.S_ISFIFO(os.fstat(sys.stdout.fileno()).st_mode):
            return False
    except OSError:
        return False
    try:
        print(flush=True)  # The original error could have come from another operation.
    except OSError as failure:
        return failure.errno in (errno.EPIPE, errno.EINVAL)
    return False


def _discard_output() -> None:
    """Prevent a second failure when Python flushes buffered output at exit."""
    with open(os.devnull, "wb") as sink:
        os.dup2(sink.fileno(), sys.stdout.fileno())


def main() -> None:
    crash.start_log(crash.default_folder())
    path = settings.default_path()
    try:
        # A name the terminal cannot draw must not stop the program.
        sys.stdout.reconfigure(errors="replace")
        build(path)()
    except Exception as error:
        if isinstance(error, OSError) and output_closed(error):
            _discard_output()
            sys.exit(1)
        problem = crash.CrashLog(crash.default_folder()).record(error, "terminal")
        texts = i18n.load(settings.load(path)[0].language)
        message = texts["failure.lead"] + "\n\n" + crash.as_text([problem], texts)
        if problem.write_error:
            message += "\n" + texts["failure.not_written"].format(reason=problem.write_error)
        try:
            print(message, flush=True)
        except OSError:
            _discard_output()
            print(message, file=sys.stderr)
        sys.exit(1)
