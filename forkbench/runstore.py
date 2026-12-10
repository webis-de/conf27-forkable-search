"""On-disk layout of one experiment run.

<output>/<name>/
  manifest.json      config + environment of the last invocation
  data/              qrels.txt, queries.tsv
  site/              generated HTML + Pagefind index (site/pagefind)
  index.json         index stats and the hash it was built with
  runs/<cfg>.trec    TREC run file per ranking config
  metrics/<cfg>.json efficiency + effectiveness metrics per ranking config
"""

import json
import platform
import subprocess
from pathlib import Path

from . import __version__


class RunStore:
    def __init__(self, root):
        self.root = Path(root)
        self.data = self.root / "data"
        self.site = self.root / "site"
        self.runs = self.root / "runs"
        self.metrics = self.root / "metrics"

    def ensure(self):
        for d in (self.data, self.runs, self.metrics):
            d.mkdir(parents=True, exist_ok=True)

    @property
    def qrels_path(self):
        return self.data / "qrels.txt"

    @property
    def queries_path(self):
        return self.data / "queries.tsv"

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
        return self.read_json(self.root / "index.json")

    def write_index_info(self, info):
        self.write_json(self.root / "index.json", info)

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
