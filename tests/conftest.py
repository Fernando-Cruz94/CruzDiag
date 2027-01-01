"""No test may write in the real folders of whoever runs them."""

import pytest


@pytest.fixture(scope="session", autouse=True)
def own_folders(tmp_path_factory):
    """Also for the programs that a test opens, which take the variables from here."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("WIN_PD_OVERRIDE_LOCAL_APPDATA", str(tmp_path_factory.mktemp("appdata")))
        yield


@pytest.fixture(autouse=True)
def never_change_windows(monkeypatch, request, tmp_path_factory):
    """No test changes the PC of whoever runs it. Only ``test_real_solutions.py`` may.

    That one is only for the machines of GitHub, which are thrown away.
    """
    if request.module.__name__ == "test_real_solutions":
        return

    def refuse(*args, **options):
        raise AssertionError("A test tried to change Windows")

    from cruzdiag.solutions import erase, system

    for name in (
        *("_run", "set_power_plan", "set_value", "set_clock", "_change_sound"),
        *("empty_recycle_bin", "run_cleaner", "close_program"),
    ):
        monkeypatch.setattr(system, name, refuse)
    real, own = erase.erase, tmp_path_factory.getbasetemp().resolve()

    def only_here(folder, *options, **named):
        """The folders that a test invented are the only ones that it can empty."""
        assert folder.resolve().is_relative_to(own), "A test tried to delete a real folder"
        real(folder, *options, **named)

    monkeypatch.setattr(erase, "erase", only_here)
