#!/usr/bin/env python3
"""Builds the Pagefind indexes behind the demo: one per (experiment, document representation) that a
commit in website/src/data/forks.json points to, plus a docs.json (title and source URL per document).

The indexes are built with forkbench itself, i.e. they are the very indexes that were evaluated, and are
copied to website/public/indexes/<experiment>/<docRep>/pagefind. Run it in the forkbench image, from the
repository root (the deploy workflow does):
  docker run --rm --user $(id -u):$(id -g) -e HOME=/tmp -v "$PWD:/work" -w /work --entrypoint python3 forkbench \
      website/scripts/build-indexes.py
"""
import gzip
import json
import shutil
import sys
import tempfile
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from forkbench import config as C  # noqa: E402
from forkbench.stages import build_one  # noqa: E402

FORKS = ROOT / "website" / "src" / "data" / "forks.json"
OUT = ROOT / "website" / "public" / "indexes"


def needed_indexes(data):
    """The (experiment, document representation) pairs of all commits, sorted."""
    return sorted({(c["index"]["experiment"], c["index"]["docRep"]) for c in data["commits"] if c.get("index")})


def source_url(experiment, doc_id, title):
    if experiment.startswith("wikipedia-"):
        return "https://en.wikipedia.org/wiki/" + quote(title.replace(" ", "_"), safe="_()")
    return f"https://www.food.com/recipe/{doc_id}"


def document_table(experiment, root=ROOT):
    """{doc id: [title, url]}; a document's text is its title, a blank line and the body."""
    table = {}
    with gzip.open(root / "data" / "tira" / experiment / "corpus.jsonl.gz", "rt", encoding="utf-8") as f:
        for line in f:
            d = json.loads(line)
            title = d["text"].split("\n", 1)[0].strip()
            table[str(d["docno"])] = [title, source_url(experiment, d["docno"], title)]
    return table


def main():
    data = json.loads(FORKS.read_text(encoding="utf-8"))
    pairs = needed_indexes(data)
    shutil.rmtree(OUT, ignore_errors=True)
    scratch = tempfile.mkdtemp(prefix="forkbench-demo-")  # keeps experiments/data untouched
    for experiment in sorted({e for e, _ in pairs}):
        cfg = C.load_config(ROOT / "experiments" / f"{experiment}.yaml", overrides=[f"output={scratch}"])
        for exp, doc_rep in pairs:
            if exp != experiment:
                continue
            store = build_one(cfg, doc_rep)
            target = OUT / experiment / doc_rep
            target.mkdir(parents=True)
            shutil.copytree(store.site / "pagefind", target / "pagefind")
        docs = document_table(experiment)
        (OUT / experiment / "docs.json").write_text(json.dumps(docs, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"{experiment}: {len(docs)} documents")
    shutil.rmtree(scratch, ignore_errors=True)
    print(f"wrote {len(pairs)} indexes to {OUT}")


if __name__ == "__main__":
    main()
