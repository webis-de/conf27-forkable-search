"""The demo website: its fork data must point at indexes that the deploy workflow can build."""

import gzip
import importlib.util
import json
from pathlib import Path

import pytest

from forkbench import config as C

ROOT = Path(__file__).resolve().parents[1]
FORKS = ROOT / "website" / "src" / "data" / "forks.json"


def load_script(name):
    spec = importlib.util.spec_from_file_location(name.replace("-", "_"), ROOT / "website" / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def indexes():
    return load_script("build-indexes")


@pytest.fixture(scope="module")
def data():
    return json.loads(FORKS.read_text(encoding="utf-8"))


def test_every_measured_commit_has_a_complete_search_setup(data):
    for c in data["commits"]:
        if c["metrics"]:
            assert c["index"]["experiment"] and c["index"]["docRep"], c["id"]
            assert c["queryRep"] and c["ranking"], c["id"]
        else:
            assert "index" not in c, c["id"]


def test_commits_point_at_indexes_of_their_experiment(data):
    for c in data["commits"]:
        if not c.get("index"):
            continue
        cfg = C.load_config(ROOT / "experiments" / f"{c['index']['experiment']}.yaml")
        assert c["index"]["docRep"] in cfg["docs"]["representations"], c["id"]
        assert c["queryRep"] in cfg["query"]["representations"].values(), c["id"]
        assert (ROOT / "data" / "tira" / c["index"]["experiment"] / "corpus.jsonl.gz").is_file()


def test_commit_graph_and_stopwords(data):
    ids = {c["id"] for c in data["commits"]}
    assert len(ids) == len(data["commits"])
    assert all(c["parent"] is None or c["parent"] in ids for c in data["commits"])
    assert "the" in data["stopwords"]


def test_needed_indexes_are_unique_and_sorted(indexes, data):
    pairs = indexes.needed_indexes(data)
    assert pairs == sorted(set(pairs))
    assert ("recipes", "raw") in pairs
    assert indexes.needed_indexes({"commits": [{"index": None}, {}]}) == []


def test_source_urls(indexes):
    assert indexes.source_url("recipes-vegan", "42", "Tofu") == "https://www.food.com/recipe/42"
    assert indexes.source_url("wikipedia-film-noir", "1", "Blue Velvet (film)") == "https://en.wikipedia.org/wiki/Blue_Velvet_(film)"


def test_document_table_reads_title_and_url(indexes, tmp_path):
    corpus = tmp_path / "data" / "tira" / "recipes"
    corpus.mkdir(parents=True)
    with gzip.open(corpus / "corpus.jsonl.gz", "wt", encoding="utf-8") as f:
        f.write(json.dumps({"docno": 7, "text": "Chicken soup\n\nboil it"}) + "\n")
    assert indexes.document_table("recipes", tmp_path) == {"7": ["Chicken soup", "https://www.food.com/recipe/7"]}


def test_pack_index_concatenates_small_files_and_keeps_the_rest(indexes, tmp_path):
    index = tmp_path / "raw" / "pagefind"
    for sub, name, blob in [("fragment", "b.pf_fragment", b"BB"), ("fragment", "a.pf_fragment", b"AAA"), ("index", "c.pf_index", b"CCCC")]:
        (index / sub).mkdir(parents=True, exist_ok=True)
        (index / sub / name).write_bytes(blob)
    (index / "pagefind.js").write_text("js")
    (index / "pagefind-ui.js").write_text("ui")
    assert indexes.pack_index(index) == 3
    table = json.loads((tmp_path / "raw" / "pack.json").read_text())
    assert table == {"files": ["fragment/a.pf_fragment", "fragment/b.pf_fragment", "index/c.pf_index"], "sizes": [3, 2, 4]}
    assert (tmp_path / "raw" / "pagefind.pack").read_bytes() == b"AAABBCCCC"
    assert sorted(p.name for p in index.iterdir()) == ["pagefind.js"]
