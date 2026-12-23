"""Technician terminal. Without a command it opens the window.

The client edition does not include this module.
"""

import errno
import os
import stat
import sys
import time
from collections.abc import Sequence
from dataclasses import fields
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console, Group
from rich.live import Live
from rich.table import Table
from rich.text import Text

from cruzdiag import (
    __version__,
    cause,
    closings,
    crash,
    device,
    devices,
    events,
    explain,
    i18n,
    identity,
    last_report,
    processes,
    report,
    scan,
    services,
    settings,
    startup,
    tech,
)
from cruzdiag.model import Limits


class Symptom(StrEnum):
    NO_INTERNET = "no-internet"
    SLOW_PC = "slow-pc"
    LOW_DISK = "low-disk"
    APPS_CLOSING = "apps-closing"
    NO_AUDIO = "no-audio"


class Level(StrEnum):
    BASIC = "basic"
    ADVANCED = "advanced"


# Names of the limits, as they are written in the terminal.
LIMITS = {field.name: field.name.replace("_", "-") for field in fields(Limits)}
COLORS = {"ok": "green", "warning": "yellow", "critical": "red"}


def columns() -> Table:
    return Table.grid(padding=(0, 3, 0, 0))


def build(path: Path) -> typer.Typer:
    """Commands with their texts in the language of the settings at ``path``."""
    current, restored = settings.load(path)
    texts = i18n.load(current.language, technician=True)
    saved_level = Level(current.level)
    cli = typer.Typer(
        help=texts["tech.help"],
        add_completion=False,
        pretty_exceptions_enable=False,
    )

    def say(text: str, style: str = "") -> None:
        # Paths are shown as they are: no markup and no line breaks inside.
        Console().print(text, style=style, markup=False, highlight=False, soft_wrap=True)

    def stop(key: str, **values: str | int) -> typer.Exit:
        say(texts[key].format(**values), "red")
        return typer.Exit(1)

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
            show()
            return
        # Everything is checked before the folder, which is created on the disk.
        if reset_tests:
            settings.reset_tests(current)
        change_servers(dns_servers or [])
        change_sites(add_sites or [], remove_sites or [])
        change_limits(new_limits or [])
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
            show()

    def change_servers(servers: list[str]) -> None:
        cleaned = []
        for text in servers:
            try:
                cleaned.append(settings.clean_server(text))
            except ValueError:
                raise stop("tech.bad_server", value=text) from None
        if len(set(cleaned)) > settings.MAX_SERVERS:
            raise stop("tech.many_servers", n=settings.MAX_SERVERS)
        if cleaned:
            current.dns_servers = list(dict.fromkeys(cleaned))

    def change_sites(add: list[str], remove: list[str]) -> None:
        sites = dict.fromkeys(current.test_sites)
        for text in [*remove, *add]:
            try:
                site = settings.clean_site(text)
            except ValueError:
                # These signs can come with a password or a key, so the text is not repeated.
                shown = crash.HIDDEN if set(text) & set("@?#=") else text
                raise stop("tech.bad_site", value=shown) from None
            if text in add:
                sites[site] = None
            elif site in sites:
                del sites[site]
            else:
                raise stop("tech.unknown_site", value=site)
        if len(sites) > settings.MAX_SITES:
            raise stop("tech.many_sites", n=settings.MAX_SITES)
        current.test_sites = list(sites)

    def change_limits(new: list[str]) -> None:
        for text in new:
            name, _, values = text.partition("=")
            name = name.strip().replace("-", "_")
            if name not in LIMITS:
                raise stop("tech.unknown_limit", value=name, names=", ".join(LIMITS.values()))
            try:
                current.limits[name] = [int(value) for value in values.split(",")]
                settings.limits(current)
            except ValueError:
                order = "tech.bad_limit_disk" if name.startswith("disk") else "tech.bad_limit"
                raise stop(order, value=text, name=LIMITS[name]) from None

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
    ) -> None:
        name = symptom.replace("-", "_")
        who = identity.read()
        if hide_names:
            who = who.without_names()
        say(texts[f"symptom.{name}"], "bold")
        say("\n".join(f"{label}: {value}" for label, value in who.lines(texts)))
        sites = current.test_sites if symptom is Symptom.NO_INTERNET else []
        steps = tech.plan(name, level=level)
        seconds = scan.seconds(steps) + bool(sites)
        say(f"{texts['choose.time'].format(seconds=seconds)}. {texts['choose.safe']}")
        say(texts["tech.stop"] + "\n")
        usage = processes.Usage() if symptom is Symptom.SLOW_PC else None
        session = scan.ScanSession(
            name, steps, crash.CrashLog(path.parent).record, settings.limits(current)
        )
        follow(session)
        result = session.result
        with Console().status("") as status:
            found = explain.explain(
                result, current.dns_servers, sites, lambda key: status.update(texts[key])
            )
        if found.sites:
            show_sites(found.sites)
        say("")
        summarize(result, found.closed)
        if found.servers:
            show_servers(found.servers)
        show_cause(result, found)
        failed = [(str(count), name) for name, count in closings.programs(session.facts)]
        show_list("tech.closings", failed, "tech.closings_note")
        show_windows(session.facts)
        if usage and result.complete:
            show_programs(usage)
            show_startup(session.facts)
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
        show_facts(sheet.facts)
        problems = sheet.problems
        if level is Level.ADVANCED:
            problems = problems + show_advanced()
        if personal:
            say(f"\n{texts['device.personal_shown']}", "yellow")
        else:
            say(f"\n{texts['device.personal_hidden']}", "dim")
        show_problems(problems)

    def show_advanced() -> list[crash.Problem]:
        """The advanced part of the sheet, when it is complete. Ctrl+C stops it."""
        session = device.start_advanced(
            crash.CrashLog(path.parent).record, settings.limits(current)
        )
        with Console().status("") as status:
            try:
                while (progress := session.progress())["running"]:
                    name = texts["check." + progress["current"]]
                    left = texts["scanning.left"].format(seconds=progress["seconds_left"])
                    status.update(f"{texts['device.reading'].format(name=name)} {left}")
                    time.sleep(0.2)
            except KeyboardInterrupt:
                session.cancel()
                raise
        for title, facts in device.advanced(session):
            say(f"\n{texts[title]}", "bold")
            show_facts(facts)
        return session.result.problems

    def show_facts(facts: list[device.Fact]) -> None:
        grid = columns()
        for fact in facts:
            grid.add_row(
                Text(texts[fact.name]),
                Text(texts[fact.data].format(**fact.values)),
                Text(
                    texts[f"status.{fact.status}"] if fact.status else "",
                    COLORS.get(fact.status, "dim"),
                ),
            )
        Console().print(grid)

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
        root = cause.find(session.result)
        console.print(table(session.result, root.consequences if root else ()))

    def table(result: scan.ScanResult, consequences: tuple[str, ...] = ()) -> Table:
        grid = columns()
        for check in list(result.checks):
            data = texts[f"data.{check.data}"].format(**check.values)
            if check.name in consequences:
                data += f", {texts['root.consequence']}"
            # Text keeps "[hidden]" as it is; a plain string would be read as a style.
            grid.add_row(
                Text(texts[f"check.{check.name}"]),
                Text(texts[f"status.{check.status}"], COLORS.get(check.status, "dim")),
                Text(data),
            )
        return grid

    def show_sites(answers: dict[str, str]) -> None:
        """Only on screen."""
        say(f"\n{texts['tech.sites']}", "bold")
        grid = columns()
        for site, answer in answers.items():
            color = "green" if answer == "open" else "yellow"
            grid.add_row(Text(site), Text(texts[f"tech.site_{answer}"], color))
        Console().print(grid)

    def show_servers(answers: dict[str, bool]) -> None:
        """Only on screen."""
        say(f"\n{texts['tech.dns_title']}", "bold")
        grid = columns()
        for server, found in answers.items():
            text = Text(texts["tech.dns_yes" if found else "tech.dns_no"])
            text.stylize("green" if found else "yellow")
            grid.add_row(Text(server), text)
        Console().print(grid)

    def summarize(result: scan.ScanResult, closed: Sequence[str] = ()) -> None:
        if result.complete:
            found = result.to_review
            key = {0: "done.none", 1: "done.one"}.get(found, "done.many")
            if found or (not closed and not result.count("skipped")):
                say(texts[key].format(n=found), "yellow" if found else "")
            if closed:
                say(texts["tech.sites_closed"].format(n=len(closed)), "yellow")
            if skipped := result.count("skipped"):
                say(texts["done.skipped"].format(n=skipped), "yellow")
        else:
            count = texts["incomplete.count"].format(done=len(result.checks), total=result.total)
            say(f"{texts['incomplete.title']}. {count}", "yellow")
        show_problems(result.problems)

    def show_problems(problems: list[crash.Problem]) -> None:
        """Errors of CruzDiag itself, if there are any."""
        if problems:
            stopped = any(problem.step == "scan" for problem in problems)
            say("\n" + texts["failure.title_scan" if stopped else "failure.title_check"], "red")
            say(crash.as_text(problems, texts))
            for reason in {problem.write_error for problem in problems} - {""}:
                say(texts["failure.not_written"].format(reason=reason), "red")

    def show_cause(result: scan.ScanResult, found: explain.Explanation) -> None:
        """What to fix first, why it matters and how. The command is shown, never run."""
        if found.unsettled:
            say(texts["root.unsettled"], "yellow")
        if not found.causes:
            if found.clean:
                say(texts[f"root.none_{result.symptom}"])
            note_mechanical(found)
            return
        root, *others = found.causes
        title = texts["root.title" if root.layer else "root.main"]
        say(f"\n{title}: {texts[f'{root.key}.title']}", "bold")
        if root.unsure:
            say(texts["root.unsure"], "yellow")
        say(f"\n{texts['root.why']}", "bold")
        say(texts[f"{root.key}.why"])
        say(f"\n{texts['root.fix']}", "bold")
        for number, step in enumerate(texts[f"{root.key}.steps"].splitlines(), 1):
            say(f"{number}. {step}")
        say(f"\n{texts[f'{root.key}.command']}")
        say(f"    {root.command}", "cyan")
        if others:
            checks = dict.fromkeys(texts[f"check.{other.check}"] for other in others)
            names = ", ".join(checks)
            say(f"\n{texts['root.also'].format(names=names)}", "yellow")
        note_mechanical(found)

    def note_mechanical(found: explain.Explanation) -> None:
        if found.mechanical:
            say(f"\n{texts['root.mechanical']}", "yellow")

    def show_programs(usage: processes.Usage) -> None:
        """Only on screen: the names say what the person uses."""
        memory, processor = usage.top()
        for key, programs in (("tech.top_memory", memory), ("tech.top_processor", processor)):
            say(f"\n{texts[key]}", "bold")
            grid = columns()
            for name, value in programs:
                amount = f"{value:.1f} GB" if programs is memory else f"{value:.1f} %"
                grid.add_row(Text(amount, justify="right"), Text(name))
            if programs:
                Console().print(grid)
            else:
                say(texts["tech.top_none"])
        say(texts["tech.top_note"], "dim")

    def show_list(title: str, rows: list[tuple[str, ...]], note: str = "") -> None:
        """Only on screen, like the programs above."""
        if not rows:
            return
        say(f"\n{texts[title]}", "bold")
        grid = columns()
        for first, *others in rows:
            grid.add_row(Text(first, justify="right"), *map(Text, others))
        Console().print(grid)
        if note:
            say(texts[note], "dim")

    def show_windows(facts: dict) -> None:
        """Services, devices and errors that the Advanced level found."""
        stopped = [(texts[f"tech.service_{s}"], name) for name, s in services.problems(facts)]
        show_list("tech.services", stopped)
        broken = [
            (texts["tech.device_code"].format(n=n), name or texts["tech.device_unknown"], model)
            for name, n, model in devices.problems(facts)
        ]
        show_list("tech.devices", broken, "tech.devices_note")
        others = [(str(count), name) for name, count in events.unclassified(facts)]
        show_list("tech.events", others, "tech.events_note")

    def show_startup(facts: dict) -> None:
        """Only on screen, like the programs above."""
        names = startup.programs(facts)
        if names is None:
            return
        say(f"\n{texts['tech.startup']}", "bold")
        for name in names or [texts["device.not_present"]]:
            say(name)
        say(texts["tech.startup_note"], "dim")

    def save_report(result: scan.ScanResult, who: identity.Identity) -> None:
        html = report.render(result, texts, current.language, who)
        try:
            saved = report.save(html, result, settings.reports_folder(current), who)
        except OSError as error:
            raise stop("done.save_error", reason=crash.reason(error)) from None
        last_report.remember(result, saved, path.parent)
        say(texts["done.saved"].format(path=saved), "green")

    def show() -> None:
        folder = str(settings.reports_folder(current))
        if not current.reports_folder:
            folder += f" ({texts['tech.default']})"
        rows = (
            ("settings.language", i18n.LANGUAGES[current.language]),
            ("tech.theme", texts[f"tech.{current.theme}"]),
            ("home.level", texts[f"home.{current.level}"]),
            ("tech.reports_folder", folder),
            ("tech.dns_servers", ", ".join(current.dns_servers)),
            ("tech.test_sites", ", ".join(current.test_sites) or texts["tech.no_sites"]),
            *limit_rows(),
            ("tech.settings_file", str(path)),
            ("settings.version", __version__),
        )
        width = max(len(texts[key]) for key, _ in rows) + 2
        for key, value in rows:
            say(f"{texts[key]:<{width}}{value}")

    def limit_rows() -> list[tuple[str, str]]:
        values = vars(settings.limits(current))
        return [
            (
                f"tech.limit_{name}",
                texts["tech.limit_values"].format(warning=pair[0], critical=pair[1]),
            )
            for name, pair in values.items()
        ]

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
