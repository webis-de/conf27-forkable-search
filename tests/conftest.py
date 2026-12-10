import pytest


@pytest.fixture(autouse=True)
def inside_container(monkeypatch):
    """Tests exercise the commands directly; delegation tests unset this."""
    monkeypatch.setenv("FORKBENCH_IN_DOCKER", "1")
