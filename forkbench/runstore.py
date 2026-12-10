"""On-disk layout of one experiment.

<output>/<name>/
  manifest.json                    config + environment of the last invocation
  summary.csv                      one row per (document rep, query rep, ranking config)
  <doc_rep>/                       one index per document representation
    site/                          generated HTML + Pagefind index (site/pagefind)
    index.json                     index stats and the hash it was built with
    <query_rep>/
      runs/<cfg>.trec              TREC run file per ranking config
      metrics/<cfg>.json           efficiency + effectiveness metrics per ranking config
"""

import json
import platform
import shutil
import subprocess
from pathlib import Path

from . import __version__


class RunStore:
    """The experiment directory, optionally narrowed to one (document rep, query rep) pair."""

    def __init__(self, root, doc_rep="raw", query_rep="raw"):
        self.root = Path(root)
        self.doc_rep, self.query_rep = doc_rep, query_rep
        self.index_root = self.root / doc_rep
        self.site = self.index_root / "site"
        self.runs = self.index_root / query_rep / "runs"
        self.metrics = self.index_root / query_rep / "metrics"

    def variant(self, doc_rep, query_rep="raw"):
        return RunStore(self.root, doc_rep, query_rep)

    def ensure(self):
        for d in (self.runs, self.metrics):
            d.mkdir(parents=True, exist_ok=True)

    def variants(self):
        """(doc_rep, query_rep) pairs that have metrics or run files on disk."""
        found = {
            (p.parents[1].name, p.parents[0].name)
            for kind in ("runs", "metrics")
            for p in self.root.glob(f"*/*/{kind}")
        }
        return sorted(found)

    def clear_results(self):
        """Drop all query results of this document representation (its index changed)."""
        for d in self.index_root.glob("*/"):
            if d.name != "site":
                shutil.rmtree(d)

    def run_path(self, name):
        return self.runs / f"{name}.trec"

    def metrics_path(self, name):
        return self.metrics / f"{name}.json"

    def read_json(self, path, default=None):
        path = Path(path)
        if not path.exists():
            return default
        with open(path, encoding="utf-8") as f:
            return json.load(f)

    def write_json(self, path, obj):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(obj, f, indent=2)

    def index_info(self):
        return self.read_json(self.index_root / "index.json")

    def write_index_info(self, info):
        self.write_json(self.index_root / "index.json", info)

    def write_manifest(self, cfg):
        self.write_json(
            self.root / "manifest.json",
            {
                "forkbench_version": __version__,
                "config": cfg,
                "python": platform.python_version(),
                "platform": platform.platform(),
                "pagefind": _pagefind_version(),
                "git_sha": _git_sha(),
            },
        )

    def metric_files(self):
        return sorted(self.metrics.glob("*.json"))


def _pagefind_version():
    from .indexing import pagefind_binary

    try:
        out = subprocess.run(
            [pagefind_binary(), "--version"], capture_output=True, text=True, check=True
        )
        return out.stdout.strip()
    except Exception:
        return None


def _git_sha():
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True
        )
        return out.stdout.strip()
    except Exception:
        return None
