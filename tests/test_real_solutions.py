"""The solutions on a real Windows: break it, solve it, undo it, and cut one in the middle.

They really change the PC, so they only run on the machines that GitHub lends and then throws
away, and only in the job that asks for them. Everywhere else all of them are skipped.
"""

import os
import subprocess
import sys
import winreg
from pathlib import Path

import pytest

from cruzdiag import condition, startup
from cruzdiag.model import MB, Context
from cruzdiag.solutions import changes, engine, fixes, places, system
from cruzdiag.solutions.changes import Change
from test_erase import MONTHS, link, put

LENT = {
    "CRUZDIAG_REAL_SOLUTIONS": "1",
    "GITHUB_ACTIONS": "true",
    "RUNNER_ENVIRONMENT": "github-hosted",
}
pytestmark = pytest.mark.skipif(
    any(os.environ.get(name) != value for name, value in LENT.items()),
    reason="Only on the machines that GitHub throws away",
)
CUT = 9  # The code of the process that is cut.
SAVER = next(guid for guid, name in condition.PLANS.items() if name == "plan_saver")
REAL = (
    "Get-CimInstance -Namespace root/StandardCimv2 MSFT_NetAdapter | "
    "Where-Object ConnectorPresent | ForEach-Object { Get-NetAdapter -IncludeHidden "
    "-Name $_.Name }"
)
# These machines have a second adapter without TCP/IP, and Windows has no DNS servers for it.
WITH_IP = (
    f"{REAL} | Where-Object {{ Get-NetIPInterface -InterfaceIndex $_.ifIndex "
    "-AddressFamily IPv4 -ErrorAction SilentlyContinue }"
)
# How to break each thing, and how to leave it well whatever happens.
BREAK = {
    "adapter_disabled": f"{REAL} | Disable-NetAdapter -Confirm:$false",
    "dns_this_pc": f"{WITH_IP} | Where-Object Status -eq Up | "
    "Set-DnsClientServerAddress -ServerAddresses 192.0.2.1",
    "certificate": "Stop-Service W32Time, vmictimesync -Force -ErrorAction SilentlyContinue; "
    "Set-Date (Get-Date).AddDays(-1095)",
    "services": "Stop-Service CryptSvc, wuauserv -Force; "
    "Set-Service CryptSvc -StartupType Disabled; Set-Service wuauserv -StartupType Disabled",
    "audio": "Stop-Service Audiosrv -Force; Set-Service Audiosrv -StartupType Disabled",
    "firewall": "Set-NetFirewallProfile -All -Enabled False",
}
# Without a network, the clock or DNS, GitHub waits for the machine until it gives up.
REPAIR = {
    "adapter_disabled": f"{REAL} | Enable-NetAdapter -Confirm:$false",
    "certificate": "if ((Get-Date).Year -lt 2026) { Set-Date (Get-Date).AddDays(1095) }",
    "dns_this_pc": f"{WITH_IP} | Set-DnsClientServerAddress -ResetServerAddresses",
}
UNDOABLE = (
    *("power_plan", "firewall", "services", "audio", "startup"),
    *("dns_this_pc", "adapter_disabled"),
)
NAME = "CruzDiag test"
# The same solution in another process, which ends without warning after its first change.
CHILD = f"""
import os, sys
from pathlib import Path
from cruzdiag.solutions import engine
real = engine._make
def make(change, undoing):
    real(change, undoing)
    if engine.changes.undoable(change):
        os._exit({CUT})
engine._make = make
doctor = engine.Engine(Path(sys.argv[1]))
doctor.apply(doctor.prepare(sys.argv[2], sys.argv[3:]).token)
"""


def shell(work: str) -> None:
    command = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command"]
    script = f"$ErrorActionPreference = 'Stop'; {work}"
    subprocess.run([*command, script], check=True, timeout=120)


def programs() -> list[str]:
    """The ones that this test put to start with Windows."""
    return [c.target for c in fixes.startup_changes() if c.shown.startswith(NAME)]


@pytest.fixture
def broken(request):
    """Break it before the test, and repair it after."""
    name = request.param
    if name == "startup":
        folder = Path(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs\Startup")
        folder.mkdir(parents=True, exist_ok=True)
        file = folder / f"{NAME} folder.cmd"
        file.write_text("exit", "ascii")
        for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            with winreg.CreateKeyEx(root, startup.RUN[0][1], 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, f"{NAME} {root % 16}", 0, winreg.REG_SZ, "cmd.exe /c exit")
        yield name
        file.unlink()
        return
    try:  # Also while it is being broken, because it may fail in the middle.
        if name == "power_plan":
            system.set_power_plan(SAVER)
        else:
            shell(BREAK[name])
        yield name
    finally:
        if name in REPAIR:
            shell(REPAIR[name])


def prepare(doctor, name):
    chosen = programs() if name == "startup" else ()
    if name == "startup":
        assert len(chosen) == 3
    return doctor.prepare(name, chosen)


def state(plan) -> list:
    return [changes.read(change) for change in plan.changes if changes.undoable(change)]


@pytest.mark.parametrize("broken", UNDOABLE, indirect=True)
def test_solve_undo_cut_and_undo_again(broken, tmp_path):
    doctor = engine.Engine(tmp_path)
    plan = prepare(doctor, broken)
    before = state(plan)
    done = doctor.apply(plan.token)
    assert done.result == "solved", done
    assert state(plan) != before
    if broken == "startup":
        assert not [name for name in startup.names() if name.startswith(NAME)]

    back = doctor.apply(doctor.prepare_undo(done.id).token)
    assert back.result == "undone", back
    assert state(plan) == before

    chosen = programs() if broken == "startup" else []
    child = [sys.executable, "-c", CHILD, str(tmp_path), broken, *chosen]
    assert subprocess.run(child, timeout=300).returncode == CUT
    after = engine.Engine(tmp_path)
    (entry,) = after.unfinished()
    assert entry.first.fix == broken
    assert after.apply(after.prepare_undo(entry.first.id).token).result == "undone"
    assert state(plan) == before and not after.unfinished()

    # It stays solved, so the machine is well for the next one.
    assert after.apply(prepare(after, broken).token).result == "solved"


@pytest.mark.parametrize("broken", ["certificate"], indirect=True)
def test_the_clock_is_set_right(broken, tmp_path):
    assert system.clock_error() < -300 * 86400
    doctor = engine.Engine(tmp_path)
    plan = doctor.prepare("certificate")
    assert not plan.undoable
    done = doctor.apply(plan.token)
    assert done.result == "solved", done
    assert abs(system.clock_error()) < 10


def test_only_the_list_is_cleaned_and_the_space_is_free(tmp_path):
    """What it says that it recovered is what the disk has now, and the traps stay."""
    local = system.local_folder()
    documents = put(Path.home() / "Documents" / NAME / "letter.txt", age=MONTHS)
    gone = [
        put(local / "Temp" / NAME / "deep" / "old", 300 * MB, MONTHS),
        put(places.windows.HOME / "Temp" / NAME / "old", 200 * MB, MONTHS),
        put(local / "D3DSCache" / NAME / "1", 100 * MB),
        put(local / r"Google\Chrome\User Data" / NAME / "Cache" / "1", 50 * MB),
        put(places.windows.HOME / "Minidump" / f"{NAME}.dmp", 50 * MB, MONTHS),
    ]
    bin_first = system.recycle_bin_size()
    thrown = put(Path.home() / "Documents" / NAME / "thrown", 100 * MB)
    shell(
        "Add-Type -AssemblyName Microsoft.VisualBasic; "
        f"[Microsoft.VisualBasic.FileIO.FileSystem]::DeleteFile('{thrown}', "
        "'OnlyErrorDialogs', 'SendToRecycleBin')"
    )
    assert system.recycle_bin_size() >= bin_first + 100 * MB
    traps = [
        documents,
        put(local / "Temp" / f"{NAME} new" / "new"),
        put(local / r"Google\Chrome\User Data" / NAME / "Cookies"),
        put(places.windows.HOME / "Minidump" / f"{NAME} new.dmp"),
        put(Path.home() / "Downloads" / f"{NAME}.zip", age=MONTHS),
    ]
    link(local / "D3DSCache" / NAME / "trap", documents.parent)

    doctor = engine.Engine(tmp_path)
    found = [change.target for change in fixes.cleaning_changes()]
    assert {"temporary", "windows_temporary", "graphics", "recycle_bin", "dumps"} <= set(found)
    plan = doctor.prepare("windows_disk", found)
    assert plan.lost and not plan.undoable
    done = doctor.apply(plan.token)
    assert done.result in ("solved", "not_solved") and len(done.made) == len(plan.changes), done
    assert all(path.exists() for path in traps) and not any(path.exists() for path in gone)
    assert not system.recycle_bin_size()
    before, after = done.free
    assert done.recovered >= 800
    # Windows writes things of its own meanwhile.
    assert abs(after - before - done.recovered) < max(150, done.recovered // 10), done


def test_the_address_is_asked_again():
    """The machine cannot be left without a router, so this only looks at the change itself."""
    check = fixes.FIXES["automatic_address"].step.run
    try:
        shell("ipconfig /release | Out-Null")
        assert check(Context()).status != "ok"
    finally:
        changes.KINDS["renew"].write(Change("renew", ""))
    assert check(Context()).status == "ok"


if __name__ == "__main__":  # The last step of GitHub, in case the tests were stopped.
    assert all(os.environ.get(name) == value for name, value in LENT.items())
    for repair in REPAIR.values():
        shell(repair)
