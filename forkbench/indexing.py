"""Build the Pagefind index for a prepared site."""

import os
import shutil
import subprocess
import time
from pathlib import Path


def pagefind_binary():
    env = os.environ.get("FORKBENCH_PAGEFIND")
    for candidate in (env, shutil.which("pagefind")):
        if candidate:
            return candidate
    raise RuntimeError("pagefind not found; install it (npm i -g pagefind) or set FORKBENCH_PAGEFIND")


def dir_size(path):
    return sum(p.stat().st_size for p in Path(path).rglob("*") if p.is_file())


def _tracker():
    """TIREx tracking is optional; returns (start, stop) callables."""
    try:
        from tirex_tracker import start_tracking, stop_tracking
    except ImportError:
        return None, None
    return start_tracking, stop_tracking


def build_index(store, log=print):
    out = store.site / "pagefind"
    if out.exists():
        shutil.rmtree(out)

    start, stop = _tracker()
    handle = None
    if start:
        try:
            handle = start()
        except Exception as e:  # e.g. the tracker cannot install its signal handler; tracking is optional
            log(f"warning: TIREx tracking disabled: {e}")
    t0 = time.perf_counter()
    proc = subprocess.run(
        [pagefind_binary(), "--site", str(store.site)],
        capture_output=True,
        text=True,
    )
    elapsed = time.perf_counter() - t0
    tracking = stop(handle) if handle else None

    if proc.returncode != 0:
        raise RuntimeError(f"pagefind failed:\n{proc.stdout}\n{proc.stderr}")

    if tracking is not None:
        (store.site.parent / "index-tracking.txt").write_text(str(tracking), encoding="utf-8")

    stats = {
        "index_time_ms": round(elapsed * 1000),
        "index_size_bytes": dir_size(out),
    }
    log(f"indexed in {elapsed:.2f}s, {stats['index_size_bytes'] / 1e6:.2f} MB")
    return stats
