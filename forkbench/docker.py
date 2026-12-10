"""Thin wrapper around the Docker CLI: the image that ships Pagefind, Chromium and forkbench."""
import os
import shutil
import subprocess
from pathlib import Path

IMAGE = os.environ.get("FORKBENCH_IMAGE", "forkbench")
ROOT = Path(__file__).resolve().parent.parent

CHROMIUM_CHECK = (
    "from playwright.sync_api import sync_playwright\n"
    "with sync_playwright() as p:\n"
    "    p.chromium.launch().close()\n"
)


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


def run_in_image(*args, entrypoint=None):
    """Run a command in the image as the current user; returns (ok, output)."""
    cmd = ["docker", "run", "--rm"]
    if hasattr(os, "getuid"):
        cmd += ["--user", f"{os.getuid()}:{os.getgid()}"]
    if entrypoint:
        cmd += ["--entrypoint", entrypoint]
    r = subprocess.run(cmd + [IMAGE, *args], capture_output=True, text=True)
    return r.returncode == 0, (r.stdout + r.stderr).strip()


def self_checks():
    """(description, args, entrypoint) for each component the image has to provide."""
    return [
        ("forkbench", ["--version"], None),
        ("pagefind", ["--version"], "pagefind"),
        ("headless Chromium", ["-c", CHROMIUM_CHECK], "python3"),
    ]
