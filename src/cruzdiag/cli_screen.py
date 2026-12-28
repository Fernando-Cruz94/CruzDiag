"""What the technician terminal writes: results, causes and lists. It decides nothing.

Technician only: the client edition does not include this module.
"""

import contextlib
import time
from collections.abc import Callable, Sequence

import typer
from rich.console import Console, Group
from rich.live import Live
from rich.table import Table
from rich.text import Text

from cruzdiag import (
    cause,
    crash,
    details,
    device,
    devices,
    drivers,
    events,
    explain,
    firmware,
    installed,
    kernel,
    processes,
    scan,
    services,
    startup,
    updates,
)

COLORS = {"ok": "green", "warning": "yellow", "critical": "red"}


def columns() -> Table:
    return Table.grid(padding=(0, 3, 0, 0))


def watch(session: scan.ScanSession, draw: Callable[[dict], None]) -> None:
    """Call ``draw`` with the progress until the scan ends. Ctrl+C stops it."""
    try:
        while (progress := session.progress())["running"]:
            draw(progress)
            time.sleep(0.2)
    except KeyboardInterrupt:
        session.cancel()
        raise


class Screen:
    """The terminal, with its texts in one language."""

    def __init__(self, texts: dict[str, str]) -> None:
        self.texts = texts

    def say(self, text: str, style: str = "") -> None:
        # Paths are shown as they are: no markup and no line breaks inside.
        Console().print(text, style=style, markup=False, highlight=False, soft_wrap=True)

    def stop(self, key: str, **values: str | int) -> typer.Exit:
        self.say(self.texts[key].format(**values), "red")
        return typer.Exit(1)

    def show_facts(self, facts: list[device.Fact]) -> None:
        grid = columns()
        for fact in facts:
            grid.add_row(
                Text(self.texts[fact.name]),
                Text(self.texts[fact.data].format(**fact.values)),
                Text(
                    self.texts[f"status.{fact.status}"] if fact.status else "",
                    COLORS.get(fact.status, "dim"),
                ),
            )
        Console().print(grid)

    def follow(self, session: scan.ScanSession) -> None:
        """Show the results as they arrive. Ctrl+C stops the scan and keeps what is done."""
        console = Console()
        with Live(console=console, auto_refresh=False, transient=True) as live:

            def draw(progress: dict) -> None:
                # All of it each time, because a later check may correct an earlier one.
                part = progress["part"]
                done = f"{self.texts['scan.percent'].format(n=part)}. " if part else ""
                text = f"{self.texts['doing.' + progress['current']]} {done}{self.left(progress)}"
                live.update(Group(self.table(session.result), Text(text, "dim")), refresh=True)

            with contextlib.suppress(KeyboardInterrupt):
                watch(session, draw)
        root = cause.find(session.result)
        console.print(self.table(session.result, root.consequences if root else ()))

    def left(self, progress: dict) -> str:
        seconds = progress["seconds_left"]
        if seconds < 120:
            return self.texts["scanning.left"].format(seconds=seconds)
        return self.texts["scanning.minutes_left"].format(minutes=round(seconds / 60))

    def duration(self, seconds: int) -> str:
        """A long time in seconds says nothing."""
        if seconds < 120:
            return self.texts["home.seconds"].format(n=seconds)
        return self.texts["home.minutes"].format(n=round(seconds / 60))

    def table(self, result: scan.ScanResult, consequences: tuple[str, ...] = ()) -> Table:
        grid = columns()
        for check in list(result.checks):
            data = self.texts[f"data.{check.data}"].format(**check.values)
            if check.name in consequences:
                data += f", {self.texts['root.consequence']}"
            # Text keeps "[hidden]" as it is; a plain string would be read as a style.
            grid.add_row(
                Text(self.texts[f"check.{check.name}"]),
                Text(self.texts[f"status.{check.status}"], COLORS.get(check.status, "dim")),
                Text(data),
            )
        return grid

    def show_sites(self, answers: dict[str, str]) -> None:
        """Only on screen."""
        self.say(f"\n{self.texts['tech.sites']}", "bold")
        grid = columns()
        for site, answer in answers.items():
            color = "green" if answer == "open" else "yellow"
            grid.add_row(Text(site), Text(self.texts[f"tech.site_{answer}"], color))
        Console().print(grid)

    def show_servers(self, answers: dict[str, bool]) -> None:
        """Only on screen."""
        self.say(f"\n{self.texts['tech.dns_title']}", "bold")
        grid = columns()
        for server, found in answers.items():
            text = Text(self.texts["tech.dns_yes" if found else "tech.dns_no"])
            text.stylize("green" if found else "yellow")
            grid.add_row(Text(server), text)
        Console().print(grid)

    def summarize(self, result: scan.ScanResult, closed: Sequence[str] = ()) -> None:
        if result.complete:
            found = result.to_review
            key = {0: "done.none", 1: "done.one"}.get(found, "done.many")
            if found or (not closed and not result.count("skipped")):
                self.say(self.texts[key].format(n=found), "yellow" if found else "")
            if closed:
                self.say(self.texts["tech.sites_closed"].format(n=len(closed)), "yellow")
            if skipped := result.count("skipped"):
                self.say(self.texts["done.skipped"].format(n=skipped), "yellow")
        else:
            count = self.texts["incomplete.count"].format(
                done=len(result.checks), total=result.total
            )
            self.say(f"{self.texts['incomplete.title']}. {count}", "yellow")
        self.show_problems(result.problems)

    def show_problems(self, problems: list[crash.Problem]) -> None:
        """Errors of CruzDiag itself, if there are any."""
        if problems:
            stopped = any(problem.step == "scan" for problem in problems)
            self.say(
                "\n" + self.texts["failure.title_scan" if stopped else "failure.title_check"], "red"
            )
            self.say(crash.as_text(problems, self.texts))
            for reason in {problem.write_error for problem in problems} - {""}:
                self.say(self.texts["failure.not_written"].format(reason=reason), "red")

    def show_cause(self, result: scan.ScanResult, found: explain.Explanation) -> None:
        """What to fix first, why it matters and how. The command is shown, never run."""
        if found.conclusion:
            self.say(f"\n{self.texts['root.conclusion']}", "bold")
            for key in found.conclusion:
                self.say(self.texts[f"verdict.{key}"])
        if found.unsettled:
            self.say(self.texts["root.unsettled"], "yellow")
        if not found.causes:
            if found.clean:
                self.say(self.texts[f"root.none_{result.symptom}"])
            self.note_mechanical(found)
            return
        root, *others = found.causes
        title = self.texts["root.title" if root.layer else "root.main"]
        self.say(f"\n{title}: {self.texts[f'{root.key}.title']}", "bold")
        self.say(self.texts[f"confidence.{root.confidence}"], "dim")
        if root.unsure:
            self.say(self.texts["root.unsure"], "yellow")
        self.say(f"\n{self.texts['root.evidence']}", "bold")
        for seen in root.evidence:
            data = self.texts[seen.data].format(**seen.values)
            self.say(f"{self.texts[f'check.{seen.check}']}: {data}")
        if root.related:
            title = self.texts[f"{root.related}.title"]
            self.say(self.texts["root.related"].format(title=title), "yellow")
        self.say(f"\n{self.texts['root.why']}", "bold")
        self.say(self.texts[f"{root.key}.why"])
        self.say(f"\n{self.texts['root.fix']}", "bold")
        for number, step in enumerate(self.texts[f"{root.key}.steps"].splitlines(), 1):
            self.say(f"{number}. {step}")
        self.say(f"\n{self.texts[f'{root.key}.command']}")
        self.say(f"    {root.command}", "cyan")
        if others:
            self.say(f"\n{self.texts['root.others']}", "bold")
            grid = columns()
            for other in others:
                grid.add_row(
                    Text(self.texts[f"status.{other.status}"], COLORS[other.status]),
                    Text(self.texts[f"confidence.{other.confidence}"]),
                    Text(self.texts[f"{other.key}.title"]),
                )
            Console().print(grid)
        self.note_mechanical(found)

    def show_care(self, found: explain.Explanation) -> None:
        """Advice of the Full and Deep modes, apart from the problems."""
        if found.care:
            self.say(f"\n{self.texts['root.care']}", "bold")
            self.say(self.texts["root.care_note"], "dim")
            for key, values in found.care:
                self.say(f"- {self.texts[f'care.{key}'].format(**values)}")

    def note_mechanical(self, found: explain.Explanation) -> None:
        if found.mechanical:
            self.say(f"\n{self.texts['root.mechanical']}", "yellow")

    def show_programs(self, usage: processes.Usage) -> None:
        """Only on screen: the names say what the person uses."""
        memory, processor = usage.top()
        for key, programs in (("tech.top_memory", memory), ("tech.top_processor", processor)):
            self.say(f"\n{self.texts[key]}", "bold")
            grid = columns()
            for name, value in programs:
                amount = f"{value:.1f} GB" if programs is memory else f"{value:.1f} %"
                grid.add_row(Text(amount, justify="right"), Text(name))
            if programs:
                Console().print(grid)
            else:
                self.say(self.texts["tech.top_none"])
        self.say(self.texts["tech.top_note"], "dim")

    def show_list(self, title: str, rows: list[tuple[str, ...]], note: str = "") -> None:
        """Only on screen, like the programs above."""
        if not rows:
            return
        self.say(f"\n{self.texts[title]}", "bold")
        grid = columns()
        for first, *others in rows:
            grid.add_row(Text(first, justify="right"), *map(Text, others))
        Console().print(grid)
        if note:
            self.say(self.texts[note], "dim")

    def show_windows(self, facts: dict) -> None:
        """What the scan found besides its results: space, programs, services, devices, errors."""
        sizes = [
            (self.texts[row["data"]].format(**row["values"]), self.texts[row["label"]])
            for row in details.places(facts)
        ]
        self.show_list("details.space", sizes, "tech.space_note")
        found = [
            (self.texts[f"tech.group_{group}"], name) for name, group in installed.names(facts)
        ]
        self.show_list("tech.installed", found, "tech.installed_note")
        near = [
            (self.texts["tech.days_ago"].format(n=n), name) for name, n in installed.recent(facts)
        ]
        self.show_list("tech.recent", near, "tech.recent_note")
        stopped = [(self.texts[f"tech.service_{s}"], name) for name, s in services.problems(facts)]
        self.show_list("tech.services", stopped)
        broken = [
            (
                self.texts["tech.device_code"].format(n=n),
                name or self.texts["tech.device_unknown"],
                model,
            )
            for name, n, model in devices.problems(facts)
        ]
        self.show_list("tech.devices", broken, "tech.devices_note")
        others = [(str(count), name) for name, count in events.unclassified(facts)]
        self.show_list("tech.events", others, "tech.events_note")
        reported = [(str(count), name) for name, count in kernel.reports(facts)]
        self.show_list("tech.reports", reported, "tech.reports_note")
        failed = [(str(count), name) for name, count in updates.failures(facts)]
        self.show_list("tech.updates", failed, "tech.updates_note")
        old = [
            (self.texts[f"tech.driver_{state}"], name or self.texts["tech.device_unknown"])
            for name, state in drivers.names(facts)
        ]
        self.show_list("tech.drivers", old, "tech.drivers_note")
        self.show_list("tech.cards", drivers.cards(facts))
        bios = [
            (maker or self.texts["check.bios"], version) for maker, version in firmware.bios(facts)
        ]
        self.show_list("tech.bios", bios, "tech.bios_note")

    def show_startup(self, facts: dict) -> None:
        """Only on screen, like the programs above."""
        names = startup.programs(facts)
        if names is None:
            return
        self.say(f"\n{self.texts['tech.startup']}", "bold")
        for name in names or [self.texts["device.not_present"]]:
            self.say(name)
        self.say(self.texts["tech.startup_note"], "dim")
