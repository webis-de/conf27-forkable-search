"""On-disk layout of one experiment.

<sites>/<dataset>/<doc_rep>-<hash>/ one per document representation, shared by all experiments
  site/                            generated HTML + Pagefind index (site/pagefind)
  index.json                       index stats and the hash it was built with

<output>/<name>/<host>/rep-<N>/    one repetition on one machine (this class' root)
  manifest.json                    config + environment of the last invocation
  summary.csv                      one row per (document rep, query rep, ranking config)
  <doc_rep>/
    index.json                     copy of the index stats, plus the path of the site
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
    """One repetition's directory, optionally narrowed to one (document rep, query rep) pair."""

    def __init__(self, root, doc_rep="raw", query_rep="raw", site_of=None):
        self.root = Path(root)
        self.doc_rep, self.query_rep = doc_rep, query_rep
        self.site_of = site_of or (lambda rep: self.root / rep / "site")
        self.index_root = self.root / doc_rep
        self.site = Path(self.site_of(doc_rep))
        self.runs = self.index_root / query_rep / "runs"
        self.metrics = self.index_root / query_rep / "metrics"

    def variant(self, doc_rep, query_rep="raw"):
        return RunStore(self.root, doc_rep, query_rep, self.site_of)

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
        """Written next to the site (shared) and into the experiment, where it also points to the site."""
        self.site.parent.mkdir(parents=True, exist_ok=True)
        self.write_json(self.site.parent / "index.json", info)
        self.index_root.mkdir(parents=True, exist_ok=True)
        self.write_json(self.index_root / "index.json", {**info, "site": str(self.site)})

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
