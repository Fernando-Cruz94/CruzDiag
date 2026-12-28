"""CruzDiag only reads. This looks at its code, so a command that changes Windows cannot slip in."""

import ast
import re
from pathlib import Path

import pytest

from cruzdiag import cause

CODE = {path.stem: path.read_text("utf-8") for path in Path(cause.__file__).parent.glob("*.py")}
# Verbs of PowerShell that change something. New-Object only makes an object in memory.
VERBS = (
    "Add|Clear|Copy|Disable|Dismount|Enable|Format|Initialize|Install|Invoke|Mount|Move"
    "|New(?!-Object)|Optimize|Register|Remove|Rename|Repair|Reset|Restart|Restore|Resume|Set"
    "|Start|Stop|Suspend|Uninstall|Unregister|Update|Write"
)
CHANGES = re.compile(
    rf"(?<![-\w])(?:{VERBS})-[A-Z]\w+"
    r"|/scannow|/scanfile|/RestoreHealth|/StartComponentCleanup|/ResetBase|/spotfix|/offlinescan"
    r"|\bchkdsk\b.*\s/\w|\breg(?:\.exe)?\s+(?:add|delete|import|restore)\b"
    r"|\bsc(?:\.exe)?\s+(?:config|create|delete|start|stop)\b"
    r"|\bnet(?:\.exe)?\s+(?:start|stop|user)\b"
    r"|\bnetsh\b.*\b(?:add|delete|reset|set)\b|\bipconfig\b.*/(?:flush|release|renew)"
    r"|\bbcdedit\b.*/|\bpowercfg\b.*\s[/-](?:c|h|s|x)|\bschtasks\b.*/(?:change|create|delete|end)"
    r"|\bpnputil\b.*/(?:add|delete|disable|enable|remove)|\bvssadmin\b.*\bdelete\b"
    r"|\bwevtutil\b.*\bcl\b|\b(?:cleanmgr|diskpart|shutdown|takeown|taskkill|icacls)\b"
    r"|\.(?:Delete|Download|Install|Put|SetValue|Terminate|Uninstall)\(",
    re.I,
)
REGISTRY = re.compile(r"winreg\.(?:Create|Delete|Set|Save|Load|KEY_(?:ALL|SET|WRITE|CREATE))\w*")
ERASES = {"remove", "removedirs", "rename", "renames", "rmdir", "rmtree", "truncate", "unlink"}
# The only files that write, and only the ones of CruzDiag: settings, reports and its own failures.
WRITERS = {"crash", "settings", "storage"}
# The only ones that open programs. None of them knows the commands that are shown to be copied.
RUNNERS = {"app", "model", "runner"}


def texts(name: str) -> list[str]:
    """Every text of a file, except its explanations."""
    tree = ast.parse(CODE[name])
    notes = {
        id(node.value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
    }
    return [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in notes
    ]


def calls(name: str) -> list[ast.Call]:
    return [node for node in ast.walk(ast.parse(CODE[name])) if isinstance(node, ast.Call)]


@pytest.mark.parametrize("name", sorted(CODE.keys() - {"cause"}))
def test_no_command_of_the_code_changes_windows(name):
    whole = [CHANGES.search(text) for text in texts(name)]
    # A command is also a list of words, which only make sense together.
    lists = [
        " ".join(item.value for item in node.elts if isinstance(item, ast.Constant) and item.value)
        for node in ast.walk(ast.parse(CODE[name]))
        if isinstance(node, (ast.List, ast.Tuple))
        and all(isinstance(getattr(item, "value", ""), str) for item in node.elts)
    ]
    assert not [found[0] for found in (*whole, *map(CHANGES.search, lists)) if found]
    assert not REGISTRY.search(CODE[name])


@pytest.mark.parametrize("name", sorted(CODE))
def test_only_the_files_of_cruzdiag_are_written(name):
    for call in calls(name):
        called = getattr(call.func, "attr", getattr(call.func, "id", ""))
        if name not in WRITERS:
            assert called not in ERASES | {"write_text", "write_bytes", "touch"}, call.lineno
        if called == "open" and name not in WRITERS and len(call.args) > 1:
            mode = ast.unparse(call.args[1])
            # The terminal writes to nowhere when there is no window to write in.
            assert not set("wax+") & set(mode) or "devnull" in ast.unparse(call.args[0]), mode


def test_the_commands_that_are_shown_are_never_run():
    imports = {
        name: {
            alias.name
            for node in ast.walk(ast.parse(code))
            if isinstance(node, (ast.Import, ast.ImportFrom))
            for alias in node.names
        }
        for name, code in CODE.items()
    }
    assert {name for name, used in imports.items() if "subprocess" in used} == RUNNERS
    assert not {name for name in RUNNERS if "cause" in imports[name]}
    # The settings only copy their own damaged file before starting again.
    assert {name for name, used in imports.items() if "shutil" in used} == {"settings"}
    assert not [name for name, code in CODE.items() if re.search(r"os\.(?:system|popen)", code)]


@pytest.mark.parametrize(
    "command",
    (
        "Remove-Item C:/a",
        "Get-Service x | Stop-Service",
        "sfc /scannow",
        "DISM /Online /Cleanup-Image /RestoreHealth",
        "chkdsk C: /f",
        "reg add HKCU",
        "sc config a start= disabled",
        "netsh winsock reset",
        "powercfg /h off",
        "$session.CreateUpdateInstaller().Install()",
    ),
)
def test_the_guard_sees_what_it_must(command):
    assert CHANGES.search(command)


@pytest.mark.parametrize(
    "command",
    ("sfc /verifyonly", "DISM /Online /Cleanup-Image /ScanHealth", "chkdsk C:", "New-Object x"),
)
def test_the_guard_lets_the_checks_pass(command):
    assert not CHANGES.search(command)
