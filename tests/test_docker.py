import subprocess

from click.testing import CliRunner

from forkbench import docker
from forkbench.cli import main


def fake_docker(monkeypatch, *, image=True, daemon=True, failing=()):
    calls = []

    def run(cmd, **kwargs):
        calls.append(cmd)
        if cmd[:2] == ["docker", "info"]:
            code = 0 if daemon else 1
        elif cmd[:3] == ["docker", "image", "inspect"]:
            code = 0 if image else 1
        elif cmd[:2] == ["docker", "run"]:
            code = 1 if any(f in cmd for f in failing) else 0
        else:
            code = 0
        return subprocess.CompletedProcess(cmd, code, stdout="", stderr="boom")

    monkeypatch.setattr(docker.shutil, "which", lambda _: "/usr/bin/docker")
    monkeypatch.setattr(docker.subprocess, "run", run)
    return calls


def verify(*args):
    return CliRunner().invoke(main, ["verify-installation", *args])


def builds(calls):
    return [c for c in calls if c[:2] == ["docker", "build"]]


def test_existing_image_is_not_rebuilt(monkeypatch):
    calls = fake_docker(monkeypatch)
    r = verify()
    assert r.exit_code == 0 and "Everything is set up" in r.output
    assert not builds(calls)


def test_missing_image_is_built(monkeypatch):
    calls = fake_docker(monkeypatch, image=False)
    assert verify().exit_code == 0
    assert builds(calls)[0] == ["docker", "build", "-t", docker.IMAGE, str(docker.ROOT)]


def test_rebuild_forces_build(monkeypatch):
    calls = fake_docker(monkeypatch)
    assert verify("--rebuild").exit_code == 0
    assert builds(calls)


def test_missing_docker_binary_is_reported(monkeypatch):
    monkeypatch.setattr(docker.shutil, "which", lambda _: None)
    r = verify()
    assert r.exit_code != 0 and "docker" in r.output


def test_unreachable_daemon_is_reported(monkeypatch):
    fake_docker(monkeypatch, daemon=False)
    r = verify()
    assert r.exit_code != 0 and "daemon" in r.output


def test_failing_component_fails_verification(monkeypatch):
    fake_docker(monkeypatch, failing=("pagefind",))
    r = verify()
    assert r.exit_code != 0
    assert "FAIL pagefind" in r.output and "ok  forkbench" in r.output
