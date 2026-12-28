"""No test may write in the real folders of whoever runs them."""

import pytest


@pytest.fixture(scope="session", autouse=True)
def own_folders(tmp_path_factory):
    """Also for the programs that a test opens, which take the variables from here."""
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("WIN_PD_OVERRIDE_LOCAL_APPDATA", str(tmp_path_factory.mktemp("appdata")))
        yield
