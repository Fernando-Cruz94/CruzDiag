"""Solutions on an invented Windows: solve, undo, cuts in the middle, and what must never happen."""

import json
import re
import subprocess
import sys
from dataclasses import replace
from datetime import datetime
from pathlib import Path

import psutil
import pytest

from cruzdiag import cause, i18n, received, scan, settings, startup, tech
from cruzdiag.model import Check
from cruzdiag.solutions import changes, engine, fixes, journal, system
from cruzdiag.solutions.changes import Change
from fake_windows import CARD, OUTPUT, PC, RUN, USER, WIFI, FakeWindows

CAUSES = sorted(fixes.FIXES)
REAL_SET_CLOCK = system.set_clock  # The guard of the tests replaces it. It refuses before moving.
UNDOABLE = sorted(set(CAUSES) - {"automatic_address", "certificate"})


@pytest.fixture
def pc(monkeypatch):
    return FakeWindows(monkeypatch.setattr)


@pytest.fixture
def doctor(tmp_path):
    return engine.Engine(tmp_path)


def prepare(doctor, name):
    chosen = [change.target for change in fixes.startup_changes()] if name == "startup" else ()
    return doctor.prepare(name, chosen)


def solve(doctor, name):
    return doctor.apply(prepare(doctor, name).token)


def undo(doctor, number):
    return doctor.apply(doctor.prepare_undo(number).token)


@pytest.mark.parametrize("name", CAUSES)
def test_each_solution_ends_with_its_check_fine(pc, doctor, name):
    pc.break_for(name)
    assert solve(doctor, name).result == "solved"
    if name == "startup":
        assert startup.names() == []
    else:
        with pytest.raises(engine.NotNow, match="already_fine"):
            doctor.prepare(name)


@pytest.mark.parametrize("name", UNDOABLE)
def test_undo_leaves_everything_as_it_was(pc, doctor, name):
    pc.break_for(name)
    before = pc.state()
    done = solve(doctor, name)
    assert pc.state() != before
    assert undo(doctor, done.id).result == "undone"
    assert pc.state() == before
    with pytest.raises(engine.NotNow, match="no_undo"):
        doctor.prepare_undo(done.id)


@pytest.mark.parametrize("name", CAUSES)
def test_the_preview_and_the_practice_change_nothing(pc, doctor, name):
    pc.break_for(name)
    before = pc.state()
    plan = prepare(doctor, name)
    assert doctor.apply(plan.token, practice=True).result == "practice"
    assert pc.state() == before and not pc.done and not doctor.journal.path.exists()


@pytest.mark.parametrize("name", UNDOABLE)
def test_a_cut_in_the_middle_is_known_and_can_be_undone(pc, doctor, name, tmp_path, monkeypatch):
    """The power goes at each of the changes. Another CruzDiag opens later."""
    pc.break_for(name)
    before, total = pc.state(), len(prepare(doctor, name).changes)
    for cut in range(total):
        real, left = engine._make, [cut]

        def make(change, undoing, real=real, left=left):
            if not left[0]:
                raise SystemExit  # Not an Exception, so nothing else is written, as in a cut.
            left[0] -= 1
            return real(change, undoing)

        with monkeypatch.context() as patch:
            patch.setattr(engine, "_make", make)
            with pytest.raises(SystemExit):
                solve(doctor, name)
        with monkeypatch.context() as patch:
            patch.setattr(journal, "_alive", lambda owner: False)
            after = engine.Engine(tmp_path)
            (entry,) = after.unfinished()
            assert entry.first.fix == name
            assert undo(after, entry.first.id).result == "undone"
            assert not after.unfinished()
        assert pc.state() == before


def test_an_undo_that_was_cut_can_be_done_again(pc, doctor, monkeypatch):
    pc.break_audio()
    before, done = pc.state(), solve(doctor, "audio")

    def cut(change, undoing):
        raise SystemExit

    with monkeypatch.context() as patch:
        patch.setattr(engine, "_make", cut)
        with pytest.raises(SystemExit):
            undo(doctor, done.id)
    monkeypatch.setattr(journal, "_alive", lambda owner: False)
    assert [entry.first.id for entry in doctor.unfinished()] == [done.id]
    assert undo(doctor, done.id).result == "undone" and pc.state() == before


def test_it_is_written_before_it_is_changed(pc, doctor, monkeypatch):
    pc.break_power_plan()
    seen = []

    def look(guid):
        seen.extend(json.loads(line) for line in doctor.journal.path.read_text().splitlines())
        pc._set_power_plan(guid)

    monkeypatch.setattr(system, "set_power_plan", look)
    solve(doctor, "power_plan")
    (line,) = seen
    assert line["event"] == "started" and line["changes"][0]["after"] == fixes.BALANCED


def test_without_the_history_nothing_is_changed(pc, doctor, monkeypatch):
    def full(*args):
        raise OSError(28, "No space left on device")

    pc.break_firewall()
    monkeypatch.setattr(journal.Journal, "_add", full)
    with pytest.raises(engine.NotNow, match="not_written"):
        solve(doctor, "firewall")
    assert not pc.done


def test_it_stops_at_the_first_change_that_windows_does_not_allow(pc, doctor):
    pc.break_audio()
    before = pc.state()
    pc.refuses = {"set_service_start"}
    done = solve(doctor, "audio")
    assert (done.result, done.reason) == ("failed", "Access is denied.")
    assert [name for name, *_ in pc.done] == ["set_service_state", "set_service_start"]
    assert undo(doctor, done.id).result == "undone" and pc.state() == before


def test_a_change_that_windows_accepts_but_does_not_make_is_not_solved(pc, doctor):
    pc.break_firewall()
    pc.useless = {"set_firewall"}
    assert solve(doctor, "firewall").result == "failed"


def test_it_is_not_solved_while_the_check_still_fails(pc, doctor):
    pc.break_automatic_address()
    pc.useless = {"renew_address"}
    done = solve(doctor, "automatic_address")
    assert (done.result, done.check.data) == ("not_solved", "automatic_address")
    with pytest.raises(engine.NotNow, match="no_undo"):  # It has nothing to give back.
        doctor.prepare_undo(done.id)


def test_the_dns_servers_stay_when_emptying_the_memory_was_enough(pc, doctor, monkeypatch):
    pc.break_dns_this_pc()
    plan = doctor.prepare("dns_this_pc")
    assert [change.kind for change in plan.changes] == ["forget_names", "dns"]
    monkeypatch.setattr(pc, "dns_works", lambda: True)
    assert doctor.apply(plan.token).result == "solved"
    assert [name for name, *_ in pc.done] == ["forget_names"]


def test_automatic_dns_is_not_offered_with_an_address_written_by_hand(pc, doctor):
    pc.break_dns_this_pc()
    pc.registry[pc.interface(CARD)]["EnableDHCP"] = 0
    assert [change.kind for change in doctor.prepare("dns_this_pc").changes] == ["forget_names"]


def test_another_firewall_leaves_the_one_of_windows_off(pc, doctor):
    pc.break_firewall()
    pc.other_firewall = True
    with pytest.raises(engine.NotNow, match="already_fine"):
        doctor.prepare("firewall")


def test_a_right_clock_is_not_touched(pc, doctor, monkeypatch):
    """Something else rejects the certificate, for example an antivirus."""
    monkeypatch.setattr(fixes.network, "open_secure_page", lambda: "certificate")
    pc.clock = 5
    with pytest.raises(engine.NotNow, match="nothing_to_change"):
        doctor.prepare("certificate")


def test_only_the_chosen_programs_are_turned_off(pc, doctor):
    pc.break_startup()
    everyone = {change.shown: change.target for change in fixes.startup_changes()}
    assert len(everyone) == 12 and everyone["Phone"].startswith("user|Store|")
    plan = doctor.prepare("startup", [everyone["Program 03"], everyone["Phone"], "user|Run|x"])
    assert len(plan.changes) == 2 and not plan.admin
    assert doctor.apply(plan.token).result == "solved"
    assert "Program 03" not in startup.names() and len(startup.names()) == 10
    assert doctor.prepare("startup", [everyone["For everyone"]]).admin
    with pytest.raises(engine.NotNow, match="nothing_to_change"):
        doctor.prepare("startup", [])


def test_what_a_company_turned_on_is_not_offered(pc):
    pc.registry[USER, rf"{startup.STORE}\Maker.Phone_abc\Task"] = {"State": 4}
    assert startup.names() == ["Phone"] and not fixes.startup_changes()


def test_undo_does_not_touch_what_someone_changed_later(pc, doctor):
    pc.break_dns_this_pc()
    done = solve(doctor, "dns_this_pc")
    pc.registry[pc.interface(CARD)]["NameServer"] = "192.0.2.99"
    pc.done.clear()
    assert undo(doctor, done.id).result == "partly" and not pc.done


def test_undo_gives_back_the_rest_when_windows_refuses_one(pc, doctor):
    """A service that does not want to stop still gets back how it starts."""
    pc.break_audio()
    before, done = pc.state(), solve(doctor, "audio")
    pc.refuses = {"set_service_state"}
    back = undo(doctor, done.id)
    assert (back.result, back.stopped) == ("failed", 5)
    assert pc.services["Audiosrv"] == ["running", "disabled"]
    pc.refuses = set()
    assert undo(doctor, done.id).result == "undone" and pc.state() == before


def test_only_what_was_made_is_undone(pc, doctor, monkeypatch):
    """Emptying the memory was enough. Later, someone else changes the servers."""
    pc.break_dns_this_pc()
    with monkeypatch.context() as patch:
        patch.setattr(pc, "dns_works", lambda: True)
        plan = pc_plan(doctor, patch, pc)
        done = doctor.apply(plan.token)
    assert (done.result, done.made) == ("solved", [0])
    pc.registry[pc.interface(CARD)]["NameServer"] = ""
    (entry,) = doctor.journal.entries()
    assert entry.first.made == [0] and not engine.can_undo(entry)


def pc_plan(doctor, patch, pc):
    """The preview while the DNS does not work yet."""
    with patch.context() as inner:
        inner.setattr(pc, "dns_works", lambda: False)
        return doctor.prepare("dns_this_pc")


def test_an_end_that_is_not_written_can_still_be_undone(pc, doctor, monkeypatch):
    pc.break_power_plan()
    plan, real = doctor.prepare("power_plan"), journal.Journal._add

    def full(self, line):
        if line["event"] == "ended":
            raise OSError(28, "No space left on device")
        real(self, line)

    with monkeypatch.context() as patch:
        patch.setattr(journal.Journal, "_add", full)
        done = doctor.apply(plan.token)
    assert done.result == "solved" and not done.written
    assert doctor.journal.entries()[0].last.outcome == "solved"
    assert undo(doctor, done.id).result == "undone"  # And the line that was missing is written.
    assert doctor.journal.path.read_text().count('"ended"') == 2


def solve_twice(pc, doctor):
    """The same problem comes back, and it is solved again."""
    pc.break_power_plan()
    first = solve(doctor, "power_plan")
    pc.break_power_plan()
    return first, solve(doctor, "power_plan")


def test_an_older_solution_waits_for_the_newer_one(pc, doctor):
    first, second = solve_twice(pc, doctor)
    pc.break_firewall()  # Another thing, so it does not count.
    solve(doctor, "firewall")
    pc.done.clear()
    with pytest.raises(engine.NotNow, match="undo_newer"):
        doctor.prepare_undo(first.id)
    assert not pc.done
    assert [entry.replaced for entry in doctor.journal.entries()] == [False, False, True]
    assert undo(doctor, second.id).result == "undone"
    assert not doctor.journal.entries()[2].replaced


def test_an_undo_that_was_shown_before_another_window_solved_it_again(pc, doctor, tmp_path):
    pc.break_power_plan()
    done, other = solve(doctor, "power_plan"), engine.Engine(tmp_path)
    old = doctor.prepare_undo(done.id)
    assert undo(other, done.id).result == "undone"
    assert solve(other, "power_plan").result == "solved"
    before, lines = pc.state(), doctor.journal.path.read_bytes()
    with pytest.raises(engine.NotNow, match="look_again"):
        doctor.apply(old.token)
    assert pc.state() == before and doctor.journal.path.read_bytes() == lines


@pytest.mark.parametrize(
    ("change", "name"),
    [
        (Change("adapter", WIFI, False, True), "Wi-Fi"),
        (Change("dns", CARD, ["192.0.2.1"], []), "Ethernet"),
        (Change("service_start", "BITS", "disabled", "manual"), "The BITS service"),
        (Change("firewall", "Public", False, True), "Public"),
        (Change("startup", "pc|Run|Antivirus", None, changes.OFF), "Antivirus"),
        (Change("startup", "user|StartupFolder|Notes.lnk", None, changes.OFF), "Notes"),
        (Change("volume", OUTPUT, 0, 30), ""),
        (Change("volume", OUTPUT.replace("a", "b"), 0, 30), OUTPUT.replace("a", "b")),
    ],
    ids=lambda value: value.kind if isinstance(value, Change) else "",
)
def test_an_undo_shows_the_name_of_windows_and_not_the_one_of_the_file(pc, doctor, change, name):
    number = doctor.journal.start("power_plan", [replace(change, shown="Another thing")])
    doctor.journal.end(number, "solved", [0])
    (shown,) = doctor.prepare_undo(number).changes
    assert shown.shown == name


def test_only_the_cut_that_was_shown_is_left_as_it_is(pc, doctor, monkeypatch):
    monkeypatch.setattr(journal, "_alive", lambda owner: False)
    change = Change("firewall", "Public", False, True)
    first = doctor.journal.start("firewall", [change])
    newer = doctor.journal.start("firewall", [change.back()], first)  # Its undo was cut too.
    with pytest.raises(engine.NotNow, match="look_again"):
        doctor.keep(first)
    assert doctor.unfinished()
    doctor.keep(newer)
    assert not doctor.unfinished()


def test_an_undo_waits_for_a_service_that_is_still_starting(pc, doctor, monkeypatch):
    """CruzDiag was closed, and Windows goes on starting what it asked for."""
    number = doctor.journal.start(
        "audio", [Change("service_state", "Audiosrv", "stopped", "running")]
    )
    monkeypatch.setattr(journal, "_alive", lambda owner: False)
    monkeypatch.setattr(engine, "EFFECT", 5)
    pc.services["Audiosrv"][0] = "start_pending"
    ends = lambda seconds: pc.services["Audiosrv"].__setitem__(0, "running")  # noqa: E731
    monkeypatch.setattr(engine.time, "sleep", ends)
    assert undo(doctor, number).result == "undone"
    assert pc.services["Audiosrv"][0] == "stopped"


CLOSED = """
import os, sys, threading, time, psutil
from cruzdiag.solutions import system
wait = [str(system.windows.SYSTEM / "ping.exe"), "-n", "60", "127.0.0.1"]
threading.Thread(target=system._run, args=(wait, 90), daemon=True).start()
while not (found := [c for c in psutil.Process().children() if c.name().lower() == "ping.exe"]):
    time.sleep(0.05)
time.sleep(1)
print(found[0].pid, flush=True)
os._exit(9)
"""


def test_a_command_never_goes_on_without_cruzdiag():
    """A real one, which only waits. Its CruzDiag closes without warning."""
    done = subprocess.run([sys.executable, "-c", CLOSED], capture_output=True, timeout=60)
    assert done.returncode == 9, done.stderr
    try:
        left = psutil.Process(int(done.stdout))
        assert left.name().lower() != "ping.exe" or not psutil.wait_procs([left], 10)[1]
    except psutil.NoSuchProcess:
        pass


def test_the_clock_is_only_moved_as_it_was_shown(monkeypatch):
    monkeypatch.setattr(system, "clock_error", lambda: 86400.0)
    with pytest.raises(system.Refused) as error:
        REAL_SET_CLOCK(300)
    assert error.value.key == "solve.look_again"


def test_a_key_that_windows_does_not_let_read_only_turns_the_undo_off(pc, monkeypatch):
    def denied(root, path):
        raise changes.Skipped("windows_no_answer")

    monkeypatch.setattr(changes.windows, "keys", denied)
    assert not changes.valid(Change("startup", r"user|Store|Maker.Phone_abc\Task", 2, 1))


def test_only_the_last_preview_can_be_applied_and_only_once(pc, doctor):
    pc.break_power_plan()
    old, new = doctor.prepare("power_plan"), doctor.prepare("power_plan")
    with pytest.raises(engine.NotNow, match="look_again"):
        doctor.apply(old.token)
    new = doctor.prepare("power_plan")
    doctor.apply(new.token)
    with pytest.raises(engine.NotNow, match="look_again"):
        doctor.apply(new.token)


def test_one_solution_at_a_time(pc, doctor):
    pc.break_power_plan()
    plan = doctor.prepare("power_plan")
    doctor._busy.acquire()
    with pytest.raises(engine.NotNow, match="busy"):
        doctor.apply(plan.token)
    assert not pc.done


def test_the_cruzdiag_of_another_user_also_counts(pc, doctor, monkeypatch):
    def denied(*args):
        raise PermissionError(13, "Access is denied", None, 5)

    pc.break_power_plan()
    plan = doctor.prepare("power_plan")
    monkeypatch.setattr(engine.storage._winapi, "CreateMutexW", denied)
    with pytest.raises(engine.NotNow, match="busy"):
        doctor.apply(plan.token)
    assert not pc.done and not doctor.journal.path.exists()


def test_a_problem_that_changed_since_the_scan_is_not_solved_blindly(pc, doctor, monkeypatch):
    fix = replace(engine.FIXES["power_plan"], data=("another",))
    monkeypatch.setitem(engine.FIXES, "power_plan", fix)
    pc.break_power_plan()
    with pytest.raises(engine.NotNow, match="another_cause"):
        doctor.prepare("power_plan")


def test_a_line_that_was_cut_does_not_lose_the_others(pc, doctor):
    pc.break_power_plan()
    first = solve(doctor, "power_plan")
    with doctor.journal.path.open("ab") as file:
        file.write(b'{"event": "started", "id": "abc", "chan')
    pc.break_firewall()
    second = solve(doctor, "firewall")
    assert [entry.first.id for entry in doctor.journal.entries()] == [second.id, first.id]


WRONG = [
    Change("command", "x", "a", "b"),
    Change("adapter", "'; Remove-Item C:/ #", False, True),
    Change("dns", CARD, ["192.0.2.1'; calc #"], []),
    Change("dns", CARD, "192.0.2.1", []),
    Change("service_start", "LanmanServer", "disabled", "automatic"),
    Change("service_start", "BITS", "disabled", "boot"),
    Change("service_state", "BITS", "running", "delete"),
    Change("firewall", "Public,Private", False, True),
    Change("power_plan", "", "381b4222", fixes.BALANCED),
    Change("startup", r"pc|..\Run|x", None, changes.OFF),
    Change("startup", "all|Run|x", None, changes.OFF),
    Change("startup", "user|Run|x", "zz", changes.OFF),
    Change("startup", r"user|Store|..\..\Run", 2, 1),
    Change("volume", "speakers", 0, 30),
    Change("volume", "{0.0.0.00000000}.{aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee}", 0, 900),
    Change("renew", ""),
]


@pytest.mark.parametrize("change", WRONG, ids=lambda change: f"{change.kind}-{change.target[:12]}")
def test_nothing_strange_is_taken_from_the_history(pc, doctor, change):
    assert not changes.valid(change)
    doctor.journal.start("power_plan", [change])
    for entry in doctor.journal.entries():
        assert not engine.can_undo(entry)
        with pytest.raises(engine.NotNow, match="no_undo"):
            doctor.prepare_undo(entry.first.id)
    assert not pc.done


@pytest.mark.parametrize(
    "text", ("", "null", "[]", '{"event": "started"}', '{"event": "ended", "id": 1}', "\xff\0")
)
def test_a_damaged_history_still_opens(doctor, text):
    doctor.journal.path.parent.mkdir()
    doctor.journal.path.write_text(text, "utf-8")
    assert doctor.journal.entries() == []


@pytest.mark.parametrize(
    "wrong",
    (
        {"id": '" data-do="x'},
        {"owner": [1, 10**400]},
        {"changes": [vars(Change("startup", "user|Run|x", "  ", changes.OFF))]},
        {"changes": [vars(Change("clock", "", float("inf")))]},
    ),
    ids=lambda wrong: next(iter(wrong)),
)
def test_a_strange_line_does_not_hide_the_others(pc, doctor, wrong):
    pc.break_power_plan()
    done = solve(doctor, "power_plan")
    line = json.loads(doctor.journal.path.read_text().splitlines()[0]) | {"id": "0" * 12} | wrong
    doctor.journal._add(line)
    doctor.journal._add({"event": "ended", "id": done.id, "outcome": "solved", "made": [7]})
    assert [entry.first.id for entry in doctor.journal.entries()] == [done.id]


@pytest.mark.parametrize("language", i18n.LANGUAGES)
def test_every_solution_has_its_texts(monkeypatch, doctor, language):
    texts = i18n.load(language, technician=True)
    for name in CAUSES:
        assert name == "startup" or name in cause.COMMANDS
        FakeWindows(monkeypatch.setattr).break_for(name)
        plan = prepare(doctor, name)
        for change in map(changes.describe, plan.changes):
            shown = [texts[change["what"]]]
            shown += [texts[k].format(**v) for k, v in filter(None, (change["before"],))]
            shown += [texts[k].format(**v) for k, v in filter(None, (change["after"],))]
            assert all(shown) and not re.search(r"[{}]", "".join(shown))
        assert texts[f"fix.{name}"]
    for end in (*journal.ENDS - {"kept"}, "practice"):
        assert texts[f"outcome.{end}"] and texts[f"outcome.{end}_text"]
    for end in ("kept", "unfinished", "running"):
        assert texts[f"outcome.{end}"]
    code = "".join(p.read_text("utf-8") for p in map(Path, (tech.__file__, engine.__file__)))
    assert all(key in texts for key in re.findall(r'"(solve\.\w+)"', code))


@pytest.mark.parametrize(
    ("seconds", "key", "n"),
    [
        (-3 * 365 * 86400, "value.days_behind", 1095),
        (7300, "value.hours_ahead", 2),
        (-300, "value.minutes_behind", 5),
    ],
)
def test_the_error_of_the_clock_in_words(seconds, key, n):
    assert changes._clock_text(seconds) == (key, {"n": n})


# What Windows is really asked.
@pytest.fixture
def asked(monkeypatch):
    """The commands, and the code that they answer."""
    found, code = [], [0]

    def run(command, timeout):
        found.append(command)
        return code[0], r'"No se permite \u00f3 algo"'

    monkeypatch.setattr(system, "_run", run)
    return found, code


def test_the_commands(asked):
    found, _ = asked
    system.set_service_start("BITS", "manual")
    system.set_service_state("BITS", "running", "stopped")
    system.set_service_state("BITS", "running", "paused")
    system.set_service_state("BITS", "stopped", "running")
    system.forget_names()
    system.renew_address()
    assert all(command[0].startswith(str(system.windows.SYSTEM)) for command in found)
    assert [command[1:] for command in found] == [
        ["config", "BITS", "start=", "demand"],
        ["start", "BITS"],
        ["continue", "BITS"],
        ["stop", "BITS"],
        ["/flushdns"],
        ["/renew"],
    ]
    found.clear()
    system.set_dns(CARD, ["192.0.2.1", "2001:db8::1"])
    system.set_dns(CARD, [])
    system.set_adapter(WIFI, True)
    system.set_firewall("Public", True)
    texts = [command[-1] for command in found]
    assert "-ServerAddresses @('192.0.2.1', '2001:db8::1')" in texts[0]
    assert "-ResetServerAddresses" in texts[1] and CARD in texts[1]
    assert WIFI in texts[2] and "$a | Enable-NetAdapter" in texts[2]
    assert "Set-NetFirewallProfile -Name Public -Enabled True" in texts[3]


def test_the_words_of_windows(asked):
    _, code = asked
    code[0] = 1
    with pytest.raises(system.Refused, match="No se permite ó algo"):
        system.set_firewall("Public", True)
    code[0] = 5
    with pytest.raises(system.Refused, match=r"\w"):
        system.set_service_start("BITS", "manual")
    code[0] = system.RUNNING_ALREADY
    system.set_service_state("BITS", "running", "stopped")


# The window.
@pytest.fixture
def api(tmp_path, pc, monkeypatch):
    api = tech.TechApi(tmp_path / "settings.json", tmp_path / "reports")
    api.accept()
    monkeypatch.setattr(tech.admin, "is_admin", lambda: True)
    return api


def scanned(api, *checks, session=None):
    result = scan.ScanResult("full", len(checks), list(checks), datetime(2026, 1, 2, 3, 4))
    result.steps = tuple(check.name for check in checks)

    class Session:
        facts: dict = {}

        def cancel(self):
            pass

    api._session = session or Session()
    api._session.result = result
    return result


SAVER = Check("power_plan", "plan_saver", "warning")


def test_a_scan_offers_only_its_own_solutions(api, pc):
    scanned(api, SAVER, Check("startup", "startup_apps", "ok", {"n": 10}))
    assert api.solutions() == {"power_plan": "", "startup": ""}
    scanned(api, Check("startup", "startup_apps", "ok", {"n": 9}))
    assert api.solutions() == {}
    pc.break_firewall()
    with pytest.raises(ValueError):
        api.prepare_solution("firewall")


def test_a_report_of_another_pc_never_changes_this_one(api, pc):
    pc.break_power_plan()
    session = object.__new__(received.Received)
    result = scan.ScanResult("full", 1, [SAVER])
    object.__setattr__(session, "result", result)
    object.__setattr__(session, "facts", {})
    api._session = session
    assert api.solutions() == {}
    with pytest.raises(ValueError):
        api.prepare_solution("power_plan")
    assert not pc.done


def test_the_switch_turns_them_off(api, pc):
    scanned(api, SAVER)
    pc.break_power_plan()
    assert api.set_solutions("off")["ok"] and api.solutions() == {}
    with pytest.raises(ValueError):
        api.prepare_solution("power_plan")
    api.set_solutions("practice")
    plan = api.prepare_solution("power_plan")
    assert plan["practice"] and api.apply_solution(plan["token"])["result"] == "practice"
    assert not pc.done and api.history() == []
    assert not api.set_solutions("always")["ok"]
    assert settings.load(api._path)[0].solutions == "practice"


def test_what_was_shown_is_forgotten_when_the_switch_changes(api, pc):
    scanned(api, SAVER)
    pc.break_power_plan()
    plan = api.prepare_solution("power_plan")
    api.set_solutions("off")
    assert not api.apply_solution(plan["token"])["ok"] and not pc.done


def another_window(api):
    return tech.TechApi(api._path, api._folder)


def test_the_switch_of_another_window_also_counts(api, pc):
    scanned(api, SAVER)
    pc.break_power_plan()
    other, plan = another_window(api), api.prepare_solution("power_plan")
    other.set_solutions("off")
    assert not api.apply_solution(plan["token"])["ok"] and not pc.done
    assert api.solutions() == {} and api.options()["solutions"] == "off"
    api.set_solutions("on")  # This one can turn them on again.
    assert another_window(api).options()["solutions"] == "on" and api.solutions()
    plan = api.prepare_solution("power_plan")
    other.set_solutions("practice")
    assert not api.apply_solution(plan["token"])["ok"] and not pc.done
    assert api.prepare_solution("power_plan")["practice"]


def test_an_undo_works_when_another_window_turns_them_off(api, pc):
    scanned(api, SAVER)
    pc.break_power_plan()
    done = api.apply_solution(api.prepare_solution("power_plan")["token"])
    plan = api.prepare_undo(done["undo"])
    another_window(api).set_solutions("off")
    assert api.apply_solution(plan["token"])["result"] == "undone"


def test_a_switch_that_was_not_saved_stays(api, monkeypatch):
    def full(*args):
        raise OSError(28, "No space left on device")

    with monkeypatch.context() as patch:
        patch.setattr(settings.storage, "replace", full)
        assert not api.set_solutions("off")["ok"]
    assert api.options()["solutions"] == "off"
    api.set_solutions("practice")
    api._path.write_text("damaged")
    assert api.options()["solutions"] == "practice"


@pytest.mark.parametrize("event", ("report", "scan"))
def test_a_preview_ends_with_its_scan(api, pc, monkeypatch, event):
    scanned(api, SAVER)
    pc.break_power_plan()
    plan = api.prepare_solution("power_plan")
    if event == "report":
        monkeypatch.setattr(api, "_read_report", lambda: ({"ok": True}, object()))
        api.open_report()
    else:
        monkeypatch.setattr(api, "_start", lambda *args: {})
        api.start_checks("full", [])
    assert not api.apply_solution(plan["token"])["ok"] and not pc.done


def test_the_history_says_which_one_goes_first(api, pc):
    solve_twice(pc, api._engine)
    assert [(o["undoable"], o["replaced"]) for o in api.history()] == [(True, False), (False, True)]


def test_the_reports_remember_the_changes_after_another_scan(api, pc, monkeypatch):
    scanned(api, SAVER)
    pc.break_power_plan()
    done = api.apply_solution(api.prepare_solution("power_plan")["token"])
    api._solved = {}  # As a new scan does.
    scanned(api, Check("power_plan", "plan_balanced", "ok"))
    page = api.preview({"kind": "customer"})
    assert "Balanced power plan" in page and "did not change anything" not in page
    api._engine = engine.Engine(api._path.parent)  # CruzDiag is opened again.
    assert "Balanced power plan" in api.preview({"kind": "customer"})
    with monkeypatch.context() as patch:  # Not known, so it is not said.
        patch.setattr(api, "_history", lambda: None)
        assert "did not change anything" not in api.preview({"kind": "customer"})
    api.apply_solution(api.prepare_undo(done["undo"])["token"])
    assert "did not change anything" in api.preview({"kind": "customer"})


def test_a_failure_says_where_it_stopped_and_what_was_made(api, pc):
    scanned(api, Check("audio", "audio_stopped", "critical"))
    pc.break_audio()
    if "audio" not in api.solutions():
        pytest.fail("The scan does not offer it")
    pc.refuses = {"set_service_start"}
    done = api.apply_solution(api.prepare_solution("audio")["token"])
    assert (done["result"], done["stopped"], done["made"]) == ("failed", 5, [0])
    assert "Access is denied." in done["reason"] and not done["warning"]
    assert api.history()[0]["made"] == [0]


def test_from_the_problem_to_the_history_and_back(api, pc):
    scanned(api, SAVER)
    pc.break_power_plan()
    plan = api.prepare_solution("power_plan")
    assert plan["ok"] and plan["undoable"] and not plan["needs_admin"]
    done = api.apply_solution(plan["token"])
    assert done["ok"] and done["result"] == "solved" and done["check"]["status"] == "ok"
    assert api.solutions() == {"power_plan": "solved"}
    page = api.document_text({"kind": "ai"})
    assert "CruzDiag" in page
    customer = api.preview({"kind": "customer"})
    assert "did not change anything" not in customer and "Balanced power plan" in customer
    (line,) = api.history()
    assert line["outcome"] == "solved" and line["undoable"] and line["id"] == done["undo"]
    again = api.apply_solution(api.prepare_undo(done["undo"])["token"])
    assert again["result"] == "undone" and again["undo"] == ""
    (line,) = api.history()
    assert line["outcome"] == "undone" and line["undo_date"] and not line["undoable"]
    assert "did not change anything" in api.preview({"kind": "customer"})


def test_it_asks_for_the_administrator_only_when_it_is_needed(api, pc, monkeypatch):
    monkeypatch.setattr(tech.admin, "is_admin", lambda: False)
    scanned(api, SAVER, Check("firewall", "firewall_off", "warning", {"off": 2, "total": 3}))
    pc.break_power_plan()
    pc.break_firewall()
    assert not api.prepare_solution("power_plan")["needs_admin"]
    assert api.prepare_solution("firewall")["needs_admin"]


def test_home_says_what_was_left_half_done(api, pc, monkeypatch):
    change = Change("firewall", "Public", False, True, "Public")
    number = api._engine.journal.start("firewall", [change])
    assert api.home()["unfinished"] == []  # This same CruzDiag is still doing it.
    monkeypatch.setattr(journal, "_alive", lambda owner: False)
    (line,) = api.home()["unfinished"]
    assert line["id"] == number and line["undoable"]
    assert api.keep_unfinished(number)["ok"] and api.home()["unfinished"] == []
    assert api.history()[0]["outcome"] == "kept"


def test_the_startup_programs_are_chosen_first_and_none_is_marked(api, pc):
    pc.break_startup()
    scanned(api, Check("startup", "startup_apps", "ok", {"n": 12}))
    answer = api.prepare_solution("startup")
    assert len(answer["programs"]) == 12 and "token" not in answer
    assert pc.registry[PC, RUN]
    refused = api.prepare_solution("startup", [])
    assert not refused["ok"] and refused["reason"]


def test_a_settings_file_never_turns_the_solutions_on(tmp_path):
    current = settings.Settings(solutions="off")
    path = tmp_path / "other.json"
    path.write_text(json.dumps({"cruzdiag_settings": 1, "solutions": "on", "theme": "light"}))
    settings.take(current, path)
    assert (current.solutions, current.theme) == ("off", "light")
    assert "solutions" not in settings.export(current)
