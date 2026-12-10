import pytest


@pytest.fixture(autouse=True)
def inside_container(monkeypatch):
    """Tests exercise the commands directly; delegation tests unset this."""
    monkeypatch.setenv("FORKBENCH_IN_DOCKER", "1")


@pytest.fixture(autouse=True)
def isolated_sites(monkeypatch, tmp_path_factory):
    """Never write generated sites into the repository."""
    from forkbench import config

    monkeypatch.setitem(config.DEFAULTS, "sites", str(tmp_path_factory.mktemp("sites")))
