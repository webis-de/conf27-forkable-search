"""Thin wrapper around the Docker CLI: the image that ships Pagefind, Chromium and forkbench."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

from . import config

IMAGE = os.environ.get("FORKBENCH_IMAGE", "forkbench")
ROOT = Path(__file__).resolve().parent.parent

CHROMIUM_CHECK = (
    "from playwright.sync_api import sync_playwright\n"
    "with sync_playwright() as p:\n"
    "    p.chromium.launch().close()\n"
)


IN_CONTAINER_ENV = "FORKBENCH_IN_DOCKER"
CACHE_VOLUME = "forkbench-cache"


class DockerError(Exception):
    pass


def require_docker():
    if not shutil.which("docker"):
        raise DockerError("`docker` not found on PATH; please install Docker first")
    if subprocess.run(["docker", "info"], capture_output=True).returncode != 0:
        raise DockerError("The Docker daemon is not reachable; is it running, and may you use it?")


def image_exists():
    return subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True).returncode == 0


def build_image():
    if not (ROOT / "Dockerfile").exists():
        raise DockerError(f"No Dockerfile in {ROOT}; install forkbench from a repository checkout (pip install -e .)")
    if subprocess.run(["docker", "build", "-t", IMAGE, str(ROOT)]).returncode != 0:
        raise DockerError("Building the Docker image failed")


def inside_container():
    return os.environ.get(IN_CONTAINER_ENV) == "1"


def _run_cmd(*, interactive=False, mounts=(), entrypoint=None):
    cmd = ["docker", "run", "--rm"]
    if interactive:
        cmd.append("-it")
    if hasattr(os, "getuid"):
        cmd += ["--user", f"{os.getuid()}:{os.getgid()}"]
    for mount in mounts:
        cmd += ["-v", mount]
    if entrypoint:
        cmd += ["--entrypoint", entrypoint]
    return cmd


def run_in_image(*args, entrypoint=None):
    """Run a command in the image as the current user; returns (ok, output)."""
    r = subprocess.run(_run_cmd(entrypoint=entrypoint) + [IMAGE, *args], capture_output=True, text=True)
    output = (r.stdout + r.stderr).strip()
    if r.returncode != 0:
        # a native binary killed by a signal prints nothing; the exit code is then the only hint
        reason = f"killed by signal {-r.returncode}" if r.returncode < 0 else f"exit code {r.returncode}"
        output = f"{output}\n({reason})".strip()
    return r.returncode == 0, output


def link_mounts(paths):
    """Mounts for symlinks that point outside the working directory (e.g. to a temporary directory).

    The link is relative to /work in the container, so its target has to exist there at the same path."""
    cwd, mounts = Path.cwd().resolve(), []
    for path in map(Path, paths):
        if not path.is_symlink() or not path.exists():
            continue
        target = path.resolve()
        if cwd not in target.parents and target != cwd and f"{target}:{target}" not in mounts:
            mounts.append(f"{target}:{target}")
    return mounts


def run_forkbench(args, ports=(), link_paths=()):
    """Run `forkbench <args>` in the image with the working directory mounted at /work; returns the exit code.

    Ports are published on the loopback interface of the host only; `link_paths` are directories
    that may be symlinks to places outside the working directory, which are mounted as well."""
    require_docker()
    if not image_exists():
        raise DockerError(f"Docker image '{IMAGE}' not found; run `forkbench verify-installation` first")
    mounts = [f"{Path.cwd()}:/work", f"{CACHE_VOLUME}:/cache", *link_mounts(link_paths)]
    cmd = _run_cmd(interactive=sys.stdin.isatty(), mounts=mounts)
    cmd += ["-e", f"FORKBENCH_HOST={config.host_name()}"]  # the container's own hostname is random
    for port in ports:
        cmd += ["-p", f"127.0.0.1:{port}:{port}"]
    return subprocess.run(cmd + [IMAGE, *args]).returncode


def self_checks():
    """(description, args, entrypoint) for each component the image has to provide."""
    return [
        ("forkbench", ["--version"], None),
        ("pagefind", ["--version"], "pagefind"),
        ("headless Chromium", ["-c", CHROMIUM_CHECK], "python3"),
    ]
