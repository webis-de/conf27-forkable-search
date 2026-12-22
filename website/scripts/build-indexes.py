#!/usr/bin/env python3
"""Builds the Pagefind indexes behind the demo: one per (experiment, document representation) that a
commit in website/src/data/forks.json points to, plus a docs.json (title and source URL per document).

The indexes are built with forkbench itself, i.e. they are the very indexes that were evaluated, and are
copied to website/public/indexes/<experiment>/<docRep>/pagefind, with the small files packed into one. Run it in the forkbench image, from the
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


PACKED_DIRS = ("fragment", "index")
UNUSED = ("pagefind-component-ui.*", "pagefind-modular-ui.*", "pagefind-ui.*", "pagefind-highlight.js", "wasm.unknown.pagefind")


def pack_index(pagefind_dir):
    """Concatenates the many small fragment/ and index/ files into pagefind.pack plus a pack.json table of
    contents ({"files": [relative path], "sizes": [bytes]} in pack order), and removes files the demo never loads.

    The browser fetches single files out of the pack with range requests (website/src/lib/pack.js), which
    turns ~10,000 files per index into about 15."""
    pagefind_dir = Path(pagefind_dir)
    files, sizes = [], []
    with open(pagefind_dir.parent / "pagefind.pack", "wb") as pack:
        for sub in PACKED_DIRS:
            for f in sorted((pagefind_dir / sub).iterdir()):
                blob = f.read_bytes()
                pack.write(blob)
                files.append(f"{sub}/{f.name}")
                sizes.append(len(blob))
            shutil.rmtree(pagefind_dir / sub)
    for pattern in UNUSED:
        for f in pagefind_dir.glob(pattern):
            f.unlink()
    (pagefind_dir.parent / "pack.json").write_text(json.dumps({"files": files, "sizes": sizes}, separators=(",", ":")), encoding="utf-8")
    return len(files)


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
            pack_index(target / "pagefind")
        docs = document_table(experiment)
        (OUT / experiment / "docs.json").write_text(json.dumps(docs, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        print(f"{experiment}: {len(docs)} documents")
    shutil.rmtree(scratch, ignore_errors=True)
    print(f"wrote {len(pairs)} indexes to {OUT}")


if __name__ == "__main__":
    main()
