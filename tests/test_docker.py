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


def delegate(monkeypatch, argv, *, image=True):
    calls = fake_docker(monkeypatch, image=image)
    monkeypatch.delenv("FORKBENCH_IN_DOCKER")
    monkeypatch.setattr("sys.argv", ["forkbench", *argv])
    return calls, CliRunner().invoke(main, argv)


def test_commands_are_delegated_to_the_image(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    calls, r = delegate(monkeypatch, ["run", "-d", "cranfield", "-s", "query.limit=5"])
    assert r.exit_code == 0
    cmd = [c for c in calls if c[:2] == ["docker", "run"]][-1]
    assert f"{tmp_path}:/work" in cmd and "forkbench-cache:/cache" in cmd
    assert cmd[cmd.index(docker.IMAGE) + 1:] == ["run", "-d", "cranfield", "-s", "query.limit=5"]


def test_delegation_propagates_the_exit_code(monkeypatch):
    calls = fake_docker(monkeypatch, failing=("report",))
    monkeypatch.delenv("FORKBENCH_IN_DOCKER")
    monkeypatch.setattr("sys.argv", ["forkbench", "report", "x"])
    assert CliRunner().invoke(main, ["report", "x"]).exit_code == 1


def test_delegation_without_image_points_to_verify_installation(monkeypatch):
    _, r = delegate(monkeypatch, ["run", "-d", "cranfield"], image=False)
    assert r.exit_code != 0 and "verify-installation" in r.output


def test_help_and_verify_are_not_delegated(monkeypatch):
    calls, r = delegate(monkeypatch, ["run", "--help"])
    assert r.exit_code == 0 and "Build, query and evaluate" in r.output
    assert not [c for c in calls if c[:2] == ["docker", "run"]]


def test_missing_sites_directory_is_linked_to_a_temporary_one(monkeypatch, tmp_path):
    from forkbench import config

    fake_docker(monkeypatch)
    sites = tmp_path / "experiments" / "sites"
    monkeypatch.setitem(config.DEFAULTS, "sites", str(sites))
    r = verify()
    assert r.exit_code == 0 and sites.is_symlink() and sites.resolve().is_dir()
    target = sites.resolve()
    assert verify().exit_code == 0 and sites.resolve() == target


def test_symlinks_to_outside_directories_are_mounted(monkeypatch, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    work = tmp_path / "work"
    (work / "experiments").mkdir(parents=True)
    (work / "inside").mkdir()
    (work / "experiments" / "sites").symlink_to(outside)
    (work / "experiments" / "local").symlink_to(work / "inside")
    (work / "experiments" / "dangling").symlink_to(tmp_path / "gone")
    monkeypatch.chdir(work)
    mounts = docker.link_mounts(["experiments/sites", "experiments/local", "experiments/dangling", "experiments/data"])
    assert mounts == [f"{outside}:{outside}"]
