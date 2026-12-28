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
    __version__,
    cause,
    changes,
    cli_settings,
    closings,
    crash,
    details,
    device,
    documents,
    events,
    explain,
    i18n,
    identity,
    last_report,
    processes,
    received,
    releases,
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
Document = options("Document", [kind for kind in documents.KINDS if kind != "pc"])
Format = options("Format", tuple(documents.FORMATS))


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
        export: Annotated[bool, typer.Option("--export", help=texts["tech.export_help"])] = False,
        take: Annotated[
            Path | None, typer.Option("--import", help=texts["tech.import_help"])
        ] = None,
    ) -> None:
        tests = dns_servers or add_sites or remove_sites or new_limits
        if export or take:
            others = tests or reset_tests or reset or reports_folder is not None
            if others or (export and take):
                raise stop("tech.alone")
            if take:
                cli_settings.take(screen, current, take, path)
            else:
                cli_settings.export(screen, current)
            return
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
        who, hidden = identity.read(), None
        if hide_names:
            who, hidden = who.without_names(), details.names_of(who)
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
        show_lists(session.facts)
        if usage and result.complete:
            screen.show_programs(usage)
            screen.show_startup(session.facts)
        screen.show_care(found)
        if save:
            save_report(result, who, details.collect(session.facts, hidden))
        if not result.complete:
            raise typer.Exit(1)

    @cli.command("open", help=texts["tech.open_help"])
    def open_report(
        file: Annotated[Path, typer.Argument(help=texts["tech.file_help"])],
        document: Annotated[
            Document | None, typer.Option("--save", help=texts["tech.document_help"])
        ] = None,
        form: Annotated[
            Format | None, typer.Option("--format", help=texts["tech.format_help"])
        ] = None,
        case: Annotated[str, typer.Option("--case", help=texts["tech.case_help"])] = "",
        other: Annotated[Path | None, typer.Option("--with", help=texts["tech.with_help"])] = None,
        hide_names: Annotated[
            bool, typer.Option("--hide-names", help=texts["tech.hide_names_help"])
        ] = False,
    ) -> None:
        if document is Document.COMPARE and other is None:
            raise stop("tech.needs_other")
        if form is Format.JSON and document is not Document.TECHNICAL:
            raise stop("tech.bad_format")
        found, second = read_file(file), read_file(other) if other else None
        names = details.names_of(found.who)
        who = found.who.without_names() if hide_names else found.who
        result = found.result
        say(last_report.heading(result.symptom, texts), "bold")
        date = f"{result.finished_at:%Y-%m-%d %H:%M}"
        say(texts["reports.arrived"].format(date=date))
        say("\n".join(f"{label}: {value}" for label, value in who.lines(texts)) + "\n")
        # Nothing is tested here: the network of this PC says nothing about the other one.
        explained = explain.explain(result, (), (), facts=found.facts)
        root = cause.find(result)
        Console().print(screen.table(result, root.consequences if root else ()))
        say("")
        screen.summarize(result)
        screen.show_cause(result, explained)
        show_lists(found.facts)
        screen.show_care(explained)
        changed = None
        if second:
            again = cause.causes(second.result, events.when(second.facts))
            changed = changes.compare(
                changes.Scan(result, explained.causes, who),
                changes.Scan(
                    second.result,
                    again,
                    second.who.without_names() if hide_names else second.who,
                ),
            )
            say("\n" + documents.as_text(documents.comparison(changed, texts)))
        if document:
            evidence = details.collect(found.facts, names if hide_names else None)
            about = documents.Case(
                result,
                explained,
                who,
                evidence,
                names,
                number=case.strip()[: documents.LONGEST_CASE] or documents.number(result),
            )
            text, suffix = documents.write(
                document.value, form or "html", about, texts, current.language, changed
            )
            owner = documents.file_owner(document.value, who)
            save_file(text, result, owner, document.value, suffix)

    @cli.command("updates", help=texts["tech.updates_help"])
    def look_for_updates() -> None:
        answer, version = releases.look()
        text = texts[f"options.update_{answer}"].format(version=version, now=__version__)
        say(text, "yellow" if answer in ("new", "failed") else "")
        if answer == "new":
            say(releases.PAGE)
        if answer == "failed":
            raise typer.Exit(1)

    def read_file(file: Path) -> received.Received:
        try:
            return received.read(file)
        except received.NotAReport as error:
            raise stop(error.key) from None
        except OSError as error:
            say(crash.reason(error), "red")
            raise typer.Exit(1) from None

    def show_lists(facts: dict) -> None:
        failed = [(str(count), name) for name, count in closings.programs(facts)]
        screen.show_list("tech.closings", failed, "tech.closings_note")
        screen.show_windows(facts)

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

    def save_report(result: scan.ScanResult, who: identity.Identity, evidence: dict) -> None:
        heading = last_report.heading(result.symptom, texts)
        html = report.render(result, texts, current.language, who, heading, evidence)
        last_report.remember(result, save_file(html, result, who), path.parent)

    def save_file(
        text: str,
        result: scan.ScanResult,
        who: identity.Identity,
        kind: str = "",
        suffix: str = ".html",
    ) -> Path:
        try:
            saved = report.save(text, result, settings.reports_folder(current), who, kind, suffix)
        except OSError as error:
            raise stop("done.save_error", reason=crash.reason(error)) from None
        say(texts["done.saved"].format(path=saved), "green")
        return saved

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


def _without_terminal() -> None:
    """With a double click there may be no terminal, and Python has nowhere to write."""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))


def main() -> None:
    _without_terminal()
    crash.start_log(crash.default_folder())
    crash.watch_threads(crash.CrashLog(crash.default_folder()))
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
