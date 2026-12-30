"""No test may write in the real folders of whoever runs them."""

import pytest


@pytest.fixture(scope="session", autouse=True)
def own_folders(tmp_path_factory):
    """Also for the programs that a test opens, which take the variables from here."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("WIN_PD_OVERRIDE_LOCAL_APPDATA", str(tmp_path_factory.mktemp("appdata")))
        yield


@pytest.fixture(autouse=True)
def never_change_windows(monkeypatch, request):
    """No test changes the PC of whoever runs it. Only ``test_real_solutions.py`` may.

    That one is only for the machines of GitHub, which are thrown away.
    """
    if request.module.__name__ == "test_real_solutions":
        return

    def refuse(*args, **options):
        raise AssertionError("A test tried to change Windows")

    from cruzdiag.solutions import system

    for name in ("_run", "set_power_plan", "set_value", "set_clock", "_change_sound"):
        monkeypatch.setattr(system, name, refuse)
