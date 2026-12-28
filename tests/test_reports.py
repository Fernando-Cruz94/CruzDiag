"""The report that travels, and what the technician makes from it. Every name is invented."""

import html
import http.client
import io
import json
import re
import urllib.error
from dataclasses import replace
from datetime import datetime, timedelta

import pytest
from typer.testing import CliRunner

from cruzdiag import (
    cause,
    changes,
    cli,
    details,
    documents,
    events,
    explain,
    i18n,
    received,
    releases,
    report,
    scan,
    settings,
    tech,
)
from cruzdiag.crash import Problem
from cruzdiag.identity import Identity
from cruzdiag.model import Check

ANA = Identity("LAPTOP-ANA", "Ana Lopez", "Maker Laptop 5")
DAY = datetime(2026, 5, 4, 10, 30)
FACTS = {
    "closings": {"programs": [("ana-tool.exe", 9), ("<b>app</b>.exe", 2)], "days": 30},
    "services": {"problems": [("Windows Update", "disabled")]},
    "devices": {"devices": [("Ana's headphones", 28, "VEN_10DE&DEV_2684")]},
    "events": {"others": [("Source (41)", 3)], "when": {"disk": (20, 2)}},
    "kernel": {"reports": [("LiveKernelEvent 141", 2)]},
    "update_failures": {"failed": [("Secret App update (KB5034441)", 3), ("Secret game", 1)]},
    "graphics": {"cards": [("Card 3000", "32.0.15.6094")]},
    "bios": {"version": [("Maker", "F.42")]},
    "drivers": {"names": [("Secret driver", "old")]},
    "startup": ["Secret startup"],
}
CHECKS = (
    Check("disk_health", "disk_failing", "critical", {"n": 1}),
    Check(
        "events",
        "events_found",
        "critical",
        dict(disk=3, hardware=0, blue=0, slow=0, off=0, other=3, days=30),
    ),
    Check("closings", "closings_found", "warning", {"n": 11, "most": 9, "days": 30}),
    Check("windows_disk", "drive_free", "ok", {"drive": "C", "free": 90, "size": 400, "n": 22}),
    Check("bios", "needs_admin", "skipped"),
)


def result_of(*checks, date=DAY, total=0, symptom="not_sure"):
    steps = tuple(check.name for check in checks) + ("memory",) * bool(total)
    return scan.ScanResult(symptom, len(steps), list(checks), date, mode="full", steps=steps)


def page(result=None, who=ANA, facts=FACTS, language="en", names=None) -> str:
    result = result or result_of(*CHECKS)
    evidence = details.collect(facts, names)
    return report.render(result, i18n.load(language), language, who, evidence=evidence)


def saved(tmp_path, html, name="report.html"):
    path = tmp_path / name
    path.write_text(html, "utf-8")
    return path


def changed(tmp_path, change) -> object:
    """A report whose data someone changed."""
    whole = page()
    found = re.search(r'(<pre id="cruzdiag-data">)(.*?)(</pre>)', whole, re.S)
    data = json.loads(html.unescape(found[2]))
    change(data)
    text = html.escape(json.dumps(data))
    return saved(tmp_path, whole[: found.start(2)] + text + whole[found.end(2) :])


def case_of(who=ANA, **options) -> documents.Case:
    result = result_of(*CHECKS)
    found = explain.explain(result, (), (), facts=FACTS)
    names = details.names_of(ANA)
    return documents.Case(result, found, who, details.collect(FACTS), names, **options)


# The report that travels


@pytest.mark.parametrize("language", i18n.LANGUAGES)
def test_the_technician_gets_the_same_diagnosis_as_on_that_pc(tmp_path, language):
    here = result_of(*CHECKS)
    there = received.read(saved(tmp_path, page(here, language=language)))
    assert there.who == ANA and there.result.to_dict() == here.to_dict()
    assert there.result.steps == here.steps
    one = explain.explain(here, (), (), facts=FACTS)
    other = explain.explain(there.result, (), (), facts=there.facts)
    assert one == other and one.causes[0].evidence
    assert events.when(there.facts) == {"disk": (20, 2)}


def test_every_scan_that_the_client_can_do_travels(tmp_path):
    for symptom, steps in scan.PLANS.items():
        checks = [Check(step.name, "windows_no_answer", "skipped") for step in steps]
        path = saved(tmp_path, page(result_of(*checks, symptom=symptom)))
        assert len(received.read(path).result.checks) == len(steps)


def test_everything_in_the_data_can_be_read_in_the_page():
    """Decision 0003: the file of the client has nothing hidden."""
    whole = page()
    shown, _ = whole.split('<pre id="cruzdiag-data">')
    for text in ("ana-tool.exe", "Times: 9", "Windows Update", "VEN_10DE&amp;DEV_2684", "Code 28"):
        assert text in shown, text
    for text in ("Source (41)", "LiveKernelEvent 141", "KB5034441", "32.0.15.6094", "F.42"):
        assert text in shown, text
    assert "First: 20 days ago. Last: 2 days ago" in shown
    assert "<b>app" not in whole and "<script" not in whole and "default-src 'none'" in whole


def test_what_does_not_help_is_left_out():
    shown = page()
    assert "Secret" not in shown and "headphones" not in shown


def test_hidden_names_are_not_in_the_lists_either():
    shown = page(who=ANA.without_names(), names=details.names_of(ANA))
    assert not re.search(r"\bana\b|lopez", shown, re.I) and "[hidden]-tool.exe" in shown


@pytest.mark.parametrize("names", (None, details.names_of(ANA)))
def test_addresses_and_mails_are_always_hidden(names):
    """Also when the names of the PC and the user are shown, which is the usual report."""
    private = ("192.0.2.55", "lab@example.org", "AA-BB-CC-DD-EE-FF", "2001:db8::7")
    apps = [(f"app{sign}{text}.exe", 3) for text in private for sign in "-_ "]
    facts = FACTS | {
        "closings": {"programs": apps[:6]},
        "events": {"others": [(name, n) for name, n in apps[6:]], "when": {}},
        "services": {"problems": [("Agent 192.0.2.55", "stopped")]},
    }
    whole = page(facts=facts, names=names)
    assert not [text for text in private if text in whole]
    assert whole.count("[hidden]") >= 2 * (len(apps) + 1)  # In the page and in its data.


@pytest.mark.parametrize("names", (None, details.names_of(ANA)))
def test_a_version_is_not_taken_for_an_address(names):
    facts = FACTS | {
        "graphics": {"cards": [("Card 3000", "9.18.13.697")]},
        "bios": {"version": [("Maker", "1.2.3.4")]},
    }
    whole = page(facts=facts, names=names)
    assert whole.count("9.18.13.697") == whole.count("1.2.3.4") == 2
    assert "Password Safe.exe" in page(facts={"closings": {"programs": [("Password Safe.exe", 3)]}})


@pytest.mark.parametrize("language", i18n.LANGUAGES)
@pytest.mark.parametrize("user", ("stop", "disable", "disk", "hidden", "times", "browsers"))
def test_a_name_that_is_also_a_word_of_cruzdiag_breaks_nothing(tmp_path, language, user):
    who = Identity(f"{user}-PC", user, "Maker")
    names, texts = details.names_of(who), i18n.load(language, technician=True)
    facts = FACTS | {
        "services": {"problems": [(f"{user} service", "stopped"), ("Other", "disabled")]},
        "space": {"places": [("browsers", 700)]},
    }
    whole = page(who=who.without_names(), facts=facts, language=language, names=names)
    there = received.read(saved(tmp_path, whole))
    states = [state for _, state in there.facts["services"]["problems"]]
    assert states == ["stopped", "disabled"] and f"{user} service" not in whole
    assert there.facts["events"]["when"] == {"disk": (20, 2)}
    for evidence in (details.collect(facts), details.collect(facts, names)):
        case = replace(case_of(), who=who, names=names, details=evidence)
        text, _ = documents.write("ai", "md", case, texts, language)
        assert f"{user} service" not in text


@pytest.mark.parametrize("length", (200, 201, 5000))
def test_a_long_name_is_cut_and_the_report_still_opens(tmp_path, length):
    name = "a" * (length - 4) + ".exe"
    who = Identity("PC", "user", "M" * length)
    whole = page(who=who, facts=FACTS | {"closings": {"programs": [(name, 3)]}})
    there = received.read(saved(tmp_path, whole))
    ((shown, times),) = there.facts["closings"]["programs"]
    assert times == 3 and len(shown) == len(there.who.model) == 200
    assert shown == name if length == 200 else shown == name[:199] + "…"
    assert whole.count(shown) == 2  # The page and its data say the same.


def test_a_name_that_grows_when_it_is_hidden_also_opens(tmp_path):
    facts = FACTS | {"closings": {"programs": [("ana " * 50, 3)]}}
    whole = page(who=ANA.without_names(), facts=facts, names=details.names_of(ANA))
    assert received.read(saved(tmp_path, whole))


def test_an_incomplete_scan_with_an_error_travels(tmp_path):
    here = result_of(CHECKS[0], total=2)
    problem = Problem("0A1B2C3D", "KeyError", "memory", "", "", "unexpected", "0.9.0", "", "", "")
    here.problems = [problem]
    there = received.read(saved(tmp_path, page(here))).result
    assert not there.complete and there.total == 2 and there.problems[0].code == "0A1B2C3D"


def test_a_report_of_a_version_before_the_list_of_space_still_opens(tmp_path):
    def before(data):
        data["format"] = 1
        del data["details"]["space"]

    there = received.read(changed(tmp_path, before))
    assert there.result.to_dict() == result_of(*CHECKS).to_dict()
    assert details.places(there.facts) == []


def test_the_sizes_travel_with_their_group(tmp_path):
    facts = FACTS | {"space": {"places": [("hibernation", 26110), ("browsers", 700)]}}
    whole = page(facts=facts)
    assert "700 MB. Can be recovered" in whole and "25.4 GB. Do not touch" in whole
    there = received.read(saved(tmp_path, whole))
    assert details.places(there.facts) == details.places(facts)


def test_an_unknown_place_is_damaged(tmp_path):
    change = put("details", "space", value=[["My photos", 5]])
    with pytest.raises(received.NotAReport, match="damaged"):
        received.read(changed(tmp_path, change))


# A file from outside is never trusted


@pytest.mark.parametrize(
    "content",
    ("", "Hello", "<html></html>", "<script id='cruzdiag-data'>{}</script>"),
)
def test_another_file_is_not_a_report(tmp_path, content):
    with pytest.raises(received.NotAReport, match="not_a_report"):
        received.read(saved(tmp_path, content))


def test_two_data_blocks_are_not_accepted(tmp_path):
    with pytest.raises(received.NotAReport, match="not_a_report"):
        received.read(saved(tmp_path, page() + '<pre id="cruzdiag-data">{}</pre>'))


def test_a_huge_file_is_not_read_whole(tmp_path):
    with pytest.raises(received.NotAReport, match="too_big"):
        received.read(saved(tmp_path, page() + " " * received.LARGEST))


def test_other_bytes_are_damaged(tmp_path):
    path = tmp_path / "report.html"
    path.write_bytes(b"\xff\xfe\x00" * 50)
    with pytest.raises(received.NotAReport, match="damaged"):
        received.read(path)


def test_a_newer_format_says_so(tmp_path):
    with pytest.raises(received.NotAReport, match="newer"):
        received.read(changed(tmp_path, lambda data: data.update(format=details.FORMAT + 1)))


def put(*path, value):
    def change(data):
        for key in path[:-1]:
            data = data[key]
        data[path[-1]] = value

    return change


@pytest.mark.parametrize(
    "change",
    (
        put("format", value=True),
        put("symptom", value="other"),
        put("mode", value="other"),
        put("cruzdiag", value="<b>1</b>"),
        put("finished", value="2026-05-04T10:30:00+00:00"),
        put("finished", value="yesterday"),
        put("steps", value=[]),
        put("steps", value=["disk_health"] * 5),
        put("steps", value=["memory"] * 200),
        put("checks", 0, "name", value="other"),
        put("checks", 0, "name", value=["disk_health"]),
        put("checks", 0, "data", value="other"),
        put("checks", 0, "status", value="fine"),
        put("checks", 0, "values", value={}),
        put("checks", 0, "values", "n", value="many"),
        put("checks", 0, "values", "n", value=-1),
        put("checks", 0, "values", "n", value=1.5),
        put("checks", 0, "values", "n", value=10**30),
        put("checks", 0, "values", "__class__", value=1),
        put("checks", 3, "values", "drive", value="C:\\Windows"),
        put("problems", value=[{"code": "x", "kind": "y", "step": "scan", "cause": "memory"}]),
        put("identity", "pc", value=5),
        put("identity", "user", value="A" * 201),
        put("identity", "hidden", value="yes"),
        put("details", "closings", value=[["app.exe", 1]] * 11),
        put("details", "closings", value=[["app.exe"]]),
        put("details", "closings", value=[["app.exe", "9"]]),
        put("details", "services", value=[["Service", "exploded"]]),
        put("details", "when", value={"disk": [2, 20]}),
        put("details", "when", value={"other": [2, 1]}),
        put("details", value=[]),
        lambda data: data.pop("identity"),
    ),
)
def test_a_changed_report_is_not_opened(tmp_path, change):
    with pytest.raises(received.NotAReport, match="damaged"):
        received.read(changed(tmp_path, change))


def test_deep_or_endless_data_is_damaged(tmp_path):
    endless = f'<pre id="cruzdiag-data">{"[" * 100_000}</pre>'
    with pytest.raises(received.NotAReport, match="damaged"):
        received.read(saved(tmp_path, endless))


def test_names_cannot_hide_signs_that_change_the_screen(tmp_path):
    path = changed(tmp_path, put("identity", "pc", value="PC\u202e\x1b[31m\n1"))
    assert received.read(path).who.pc == "PC[31m1"


def test_hidden_names_that_are_still_in_the_file_are_not_shown(tmp_path):
    who = received.read(changed(tmp_path, put("identity", "hidden", value=True))).who
    assert (who.pc, who.user) == ("", "")


# The documents

EVERY_FORM = [("technical", "html"), ("technical", "md"), ("customer", "html")]
EVERY_FORM += [("customer", "md"), ("ai", "md")]


@pytest.mark.parametrize("language", i18n.LANGUAGES)
@pytest.mark.parametrize(("kind", "form"), EVERY_FORM)
def test_each_document_has_what_it_is_for(language, kind, form):
    texts = i18n.load(language, technician=True)
    text, suffix = documents.write(
        kind, form, case_of(number="CASE-7", notes="Changed <the> disk"), texts, language
    )
    assert suffix == f".{form}" and texts["disk_health.why"].split(".")[0] in text
    assert not re.search(r"\{\w+\}", re.sub(r"<style>.*</style>", "", text, flags=re.S))
    command = cause.COMMANDS["disk_health"]
    assert (command in html.unescape(text)) == (kind == "technical")
    assert ("CASE-7" in text) == ("LAPTOP-ANA" in text) == (kind != "ai")
    assert ("data:image/png;base64" in text) == ((kind, form) == ("customer", "html"))
    if form == "html":
        assert "Changed &lt;the&gt; disk" in text and "<script" not in text
    if kind == "customer":
        assert "ana-tool" not in text and texts["documents.no_changes"] in text


@pytest.mark.parametrize("language", i18n.LANGUAGES)
def test_the_file_for_an_ai_has_no_names_or_personal_data(language):
    facts = json.loads(json.dumps(FACTS))
    personal = ["ana@example.com", "10.1.2.3", "AA-BB-CC-DD-EE-FF", r"C:\Users\Ana\app.exe"]
    facts["closings"]["programs"] = [[f"tool {text}", 2] for text in personal]
    facts["events"]["others"].append(["laptop-ana service (7)", 1])
    facts["events"]["when"] = {"disk": (20, 2)}
    who = replace(ANA, model="Ana Lopez's PC")
    case = replace(
        case_of(number="CASE-7", notes="Call Ana", system="Windows 11"),
        who=who,
        details=details.collect(facts),
    )
    text, _ = documents.write("ai", "md", case, i18n.load(language, technician=True), language)
    assert not re.search(r"\bana\b|lopez|laptop-ana|CASE-7|example\.com", text, re.I)
    assert not any(value in text for value in personal) and "Windows 11" in text
    assert documents.file_owner("ai", ANA).file_part() == ""


@pytest.mark.parametrize("kind", ("customer", "ai", "compare"))
def test_json_is_only_for_the_technical_report(kind):
    if kind == "ai":  # It is always text.
        assert documents.write(kind, "json", case_of(), i18n.load("en", True), "en")[1] == ".md"
        return
    with pytest.raises(ValueError):
        documents.write(kind, "json", case_of(), i18n.load("en", True), "en")


def test_json_has_the_report_and_the_diagnosis():
    data = json.loads(documents.as_data(case_of(number="CASE-7")))
    assert data["case"] == "CASE-7" and data["identity"]["pc"] == "LAPTOP-ANA"
    assert data["causes"][0]["key"] == "disk_health" and data["conclusion"]
    assert len(data["checks"]) == len(CHECKS)


def test_the_address_of_an_own_site_is_not_in_any_document():
    root = cause.own_site("https://intranet.example.com")
    case = case_of()
    case = replace(case, found=replace(case.found, causes=[root]))
    texts = i18n.load("en", technician=True)
    for form in ("html", "md", "json"):
        assert "intranet" not in documents.write("technical", form, case, texts, "en")[0]


def test_a_name_cannot_become_part_of_the_markdown():
    text = documents._plain("![x](http://a.test) <img> | `c`\n# title")
    assert "](" not in text and "<" not in text and "\n" not in text and "`" not in text


@pytest.mark.parametrize("language", i18n.LANGUAGES)
def test_the_summary_for_a_ticket_is_short(language):
    texts = i18n.load(language, technician=True)
    text = documents.ticket(case_of(number="CASE-7"), texts)
    assert "CASE-7" in text and texts["disk_health.title"] in text and len(text) < 2000


# Before and after


def scan_of(*checks, date=DAY, who=ANA, total=0):
    result = result_of(*checks, date=date, total=total)
    return changes.Scan(result, cause.causes(result, {}), who)


MEMORY = {
    status: Check("memory", "memory_use", status, {"n": n, "free": 1, "size": 8})
    for status, n in (("ok", 40), ("warning", 86), ("critical", 97))
}
LATER = DAY + timedelta(days=1)


def test_the_comparison_goes_from_the_older_to_the_newer():
    before = scan_of(MEMORY["critical"], CHECKS[3])
    after = scan_of(MEMORY["ok"], CHECKS[3], date=LATER)
    for one, other in ((before, after), (after, before)):
        found = changes.compare(one, other)
        assert (found.before, found.after) == (before, after)
        assert found.solved == ["memory"] and not (found.new or found.still or found.not_checked)
        assert [row[0] for row in found.checks] == ["fixed"] and found.same == 1


def test_a_problem_that_was_not_looked_at_is_not_solved():
    skipped = Check("memory", "windows_no_answer", "skipped")
    for after in (
        scan_of(CHECKS[3], date=LATER),
        scan_of(skipped, date=LATER),
        scan_of(CHECKS[3], date=LATER, total=2),
    ):
        found = changes.compare(scan_of(MEMORY["critical"]), after)
        assert found.not_checked == ["memory"] and not found.solved


def test_better_worse_and_new_problems():
    found = changes.compare(
        scan_of(MEMORY["warning"], CHECKS[3]), scan_of(MEMORY["critical"], *CHECKS[:1], date=LATER)
    )
    assert found.still == ["memory"] and found.new == ["disk_health"]
    assert found.checks[0][0] == "worse"


def test_old_errors_of_the_logs_are_explained():
    found = changes.compare(scan_of(CHECKS[1]), scan_of(CHECKS[1], date=LATER))
    assert found.from_logs and found.still == ["events_disk"]


@pytest.mark.parametrize("language", i18n.LANGUAGES)
def test_another_pc_is_noticed(language):
    texts = i18n.load(language, technician=True)
    other = scan_of(MEMORY["ok"], date=LATER, who=Identity("OTHER", "x", "Other 1"))
    found = changes.compare(scan_of(MEMORY["critical"]), other)
    assert found.other_pc
    text, _ = documents.write("compare", "md", case_of(), texts, language, found)
    assert texts["documents.other_pc"] in text and texts["memory.title"] in text
    hidden = scan_of(MEMORY["ok"], who=ANA.without_names(), date=LATER)
    assert not changes.compare(scan_of(MEMORY["critical"]), hidden).other_pc


# The window


@pytest.fixture
def api(tmp_path, monkeypatch):
    monkeypatch.setattr(tech.app.subprocess, "Popen", lambda command: None)
    api = tech.TechApi(tmp_path / "settings.json", tmp_path / "reports")
    api.accept()
    return api


def choose(monkeypatch, path):
    monkeypatch.setattr(tech, "ask_file", lambda start, kind: path and str(path))


def test_a_received_report_is_never_tested_on_this_pc(api, tmp_path, monkeypatch):
    fail = Check("dns", "names_found", "critical", {"n": 0, "total": 3})
    choose(monkeypatch, saved(tmp_path, page(result_of(fail))))
    for name in ("ask_servers", "open_sites"):
        monkeypatch.setattr(explain.compare, name, lambda *args: pytest.fail("It used the network"))
    monkeypatch.setattr(tech.device, "read", lambda **options: pytest.fail("It read this PC"))
    assert api.open_report() == {"ok": True, "changed": True}
    result, found = api.result(), api.explain()
    assert result["received"] and result["identity"]["pc"] == "LAPTOP-ANA"
    assert found["causes"][0]["key"] == "dns_critical" and found["closings"][0][1] == 9
    assert not api.progress()["running"] and api.cancel_scan()
    text = api.preview({"kind": "technical", "sheet": True})
    assert "LAPTOP-ANA" in text


def test_a_bad_file_keeps_the_scan_that_was_open(api, tmp_path, monkeypatch):
    choose(monkeypatch, saved(tmp_path, page()))
    api.open_report()
    choose(monkeypatch, saved(tmp_path, "Hello", "other.html"))
    answer = api.open_report()
    assert not answer["ok"] and answer["reason"] == i18n.load("en", True)["received.not_a_report"]
    choose(monkeypatch, tmp_path / "missing.html")
    assert not api.open_report()["ok"]
    choose(monkeypatch, None)
    assert api.open_report() == {"ok": True, "changed": False}
    assert api.result()["identity"]["pc"] == "LAPTOP-ANA"


def test_what_is_seen_is_what_is_saved(api, tmp_path, monkeypatch):
    choose(monkeypatch, saved(tmp_path, page()))
    api.open_report()
    assert api.preview({"kind": "compare"}) == ""
    choose(monkeypatch, saved(tmp_path, page(result_of(MEMORY["ok"], date=LATER)), "b.html"))
    assert api.compare_with()["changed"]
    for kind in documents.KINDS:
        options = {"kind": kind, "case": "CASE-7"}
        shown, answer = api.preview(options), api.save_document(options)
        text = (api._folder / answer["name"]).read_text("utf-8")
        if kind == "ai":
            assert answer["name"] == "CruzDiag_2026-05-04_ai.md"
            assert text == api.document_text(options)
        else:
            assert text == shown and answer["name"].endswith(".html") and "ANA" in answer["name"]
    with pytest.raises(ValueError):
        api.preview({"kind": "../other"})


def test_hiding_the_names_reaches_every_document(api, tmp_path, monkeypatch):
    choose(monkeypatch, saved(tmp_path, page()))
    api.open_report()
    api.compare_with()
    api.hide_names(True)
    for kind in documents.KINDS:
        text = api.preview({"kind": kind})
        assert not re.search(r"\bana\b|lopez", text, re.I), kind
        assert "ANA" not in api.save_document({"kind": kind})["name"]
    assert not re.search(r"\bana\b|lopez", api.ticket({}), re.I)
    assert not re.search(r"\bana\b|lopez", json.dumps(api.result()), re.I)


def test_a_document_that_cannot_be_saved_gives_a_reason(api, tmp_path, monkeypatch):
    choose(monkeypatch, saved(tmp_path, page()))
    api.open_report()
    api._folder.write_text("a file, not a folder")
    answer = api.save_document({"kind": "technical"})
    assert not answer["ok"] and answer["reason"]


# Settings and newer versions


def test_settings_travel_without_the_consent_or_the_folder(api, tmp_path, monkeypatch):
    api.set_language("es")
    api.set_theme("light")
    api.set_servers(["9.9.9.9"])
    api._settings.reports_folder = str(tmp_path / "Ana")
    path = api.export_settings()["path"]
    text = open(path, encoding="utf-8").read()
    assert not any(word in text for word in ("accepted", "notice", "reports_folder", "Ana"))
    other = tech.TechApi(tmp_path / "b" / "settings.json", tmp_path / "b")
    choose(monkeypatch, path)
    answer = other.import_settings()
    assert answer["ok"] and (answer["language"], answer["theme"]) == ("es", "light")
    kept, _ = settings.load(tmp_path / "b" / "settings.json")
    assert kept.dns_servers == ["9.9.9.9"] and not kept.agreed and kept.reports_folder == ""


@pytest.mark.parametrize(
    "content",
    (
        "",
        "[]",
        "{}",
        '{"cruzdiag_settings": 2}',
        '{"cruzdiag_settings": 1, "language": "xx"}',
        '{"cruzdiag_settings": 1, "theme": "light", "dns_servers": ["a.test"]}',
        '{"cruzdiag_settings": 1, "limits": {"memory": [99, 1]}}',
        "[" * 100_000,
        " " * 70_000,
    ),
)
def test_a_wrong_settings_file_changes_nothing(tmp_path, content):
    current = settings.Settings()
    with pytest.raises(ValueError):
        settings.take(current, saved(tmp_path, content, "a.json"))
    assert current == settings.Settings()


def test_an_imported_file_cannot_give_the_consent(tmp_path):
    current = settings.Settings()
    text = '{"cruzdiag_settings": 1, "accepted": true, "notice": 99, "reports_folder": "C:\\\\x"}'
    settings.take(current, saved(tmp_path, text, "a.json"))
    assert current == settings.Settings()


def github(monkeypatch, answer):
    asked = []

    def urlopen(request, timeout):
        asked.append(request)
        if isinstance(answer, Exception):
            raise answer
        return io.BytesIO(answer)

    monkeypatch.setattr(releases.urllib.request, "urlopen", urlopen)
    return asked


@pytest.mark.parametrize(
    ("answer", "expected"),
    (
        (b'{"tag_name": "v99.0.0"}', ("new", "99.0.0")),
        (b'{"tag_name": "v0.1.0"}', ("current", "0.1.0")),
        (b'{"tag_name": "<b>"}', ("failed", "")),
        (b"[]", ("failed", "")),
        (b"no", ("failed", "")),
        (urllib.error.HTTPError("", 404, "", {}, None), ("none", "")),
        (urllib.error.HTTPError("", 403, "", {}, None), ("failed", "")),
        (urllib.error.URLError("no internet"), ("failed", "")),
        (TimeoutError(), ("failed", "")),
    ),
)
def test_newer_versions(monkeypatch, answer, expected):
    (asked,) = [github(monkeypatch, answer)]
    assert releases.look() == expected
    assert len(asked) == 1 and dict(asked[0].header_items()) == {"User-agent": "CruzDiag"}


# The terminal


def test_the_terminal_opens_a_report_and_saves_documents(tmp_path):
    path = tmp_path / "settings.json"
    settings.save(settings.Settings(reports_folder=str(tmp_path / "out")), path)
    one = saved(tmp_path, page())
    two = saved(tmp_path, page(result_of(MEMORY["ok"], date=LATER)), "b.html")

    def run(*options):
        return CliRunner().invoke(cli.build(path), [*map(str, options)])

    texts = i18n.load("en", technician=True)
    shown = run("open", one)
    assert shown.exit_code == 0, shown.output
    for text in (texts["disk_health.title"], "LAPTOP-ANA", "ana-tool.exe", "2026-05-04 10:30"):
        assert text in shown.output
    assert not (tmp_path / "out").exists()
    for kind, form in (("technical", "json"), ("customer", "html"), ("ai", "md")):
        done = run("open", one, "--save", kind, "--format", form, "--case", "CASE-7")
        assert done.exit_code == 0, done.output
    done = run("open", one, "--save", "compare", "--with", two, "--hide-names")
    assert done.exit_code == 0 and texts["documents.changed"] in done.output
    assert "LAPTOP-ANA" not in done.output
    names = sorted(file.name for file in (tmp_path / "out").iterdir())
    assert len(names) == 4 and sum("ANA" in name for name in names) == 2
    assert run("open", one, "--save", "compare").exit_code == 1
    assert run("open", one, "--save", "customer", "--format", "json").exit_code == 1
    bad = run("open", saved(tmp_path, "Hello", "c.html"))
    assert bad.exit_code == 1 and "not a report" in bad.output
    assert run("open", tmp_path / "missing.html").exit_code == 1


def test_the_terminal_moves_the_settings_and_looks_for_versions(tmp_path, monkeypatch):
    path = tmp_path / "settings.json"
    folder = str(tmp_path / "out")
    settings.save(settings.Settings("es", "light", reports_folder=folder), path)

    def run(*options):
        return CliRunner().invoke(cli.build(path), [*map(str, options)])

    assert run("settings", "--export").exit_code == 0
    (file,) = (tmp_path / "out").iterdir()
    settings.save(settings.Settings(), path)
    assert run("settings", "--export", "--import", file).exit_code == 1
    assert run("settings", "--import", file, "--reset-tests").exit_code == 1
    assert run("settings", "--import", file).exit_code == 0
    assert settings.load(path)[0].language == "es"
    monkeypatch.setattr(releases, "look", lambda: ("new", "99.0.0"))
    done = run("updates")
    assert done.exit_code == 0 and "99.0.0" in done.output and releases.PAGE in done.output
    monkeypatch.setattr(releases, "look", lambda: ("failed", ""))
    assert run("updates").exit_code == 1


def test_an_answer_cut_in_the_middle_is_only_a_failed_look(monkeypatch):
    github(monkeypatch, http.client.IncompleteRead(b""))
    assert releases.look() == ("failed", "")
