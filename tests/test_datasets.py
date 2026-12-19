import json
import sys
from types import SimpleNamespace
from unittest import mock

import pytest

from forkbench import config as C
from forkbench import datasets, tira
from forkbench.runstore import RunStore


def fake_dataset():
    docs = [SimpleNamespace(doc_id=i, default_text=(lambda i=i: f"text of {i} <b>&")) for i in ("d1", "d2", "d3")]
    queries = [SimpleNamespace(query_id=q, text=f"query  {q}\nx") for q in ("1", "2", "3")]
    qrels = [
        SimpleNamespace(query_id="1", doc_id="d1", relevance=1),
        SimpleNamespace(query_id="2", doc_id="d3", relevance=2),  # d3 dropped by max_docs
        SimpleNamespace(query_id="3", doc_id="d2", relevance=0),
    ]
    return SimpleNamespace(
        docs_iter=lambda: iter(docs), queries_iter=lambda: iter(queries), qrels_iter=lambda: iter(qrels)
    )


def make(tmp_path, dataset="cranfield", *overrides):
    cfg = C.load_config(None, [f"output={tmp_path}", *overrides], dataset=dataset, name="t")
    return cfg, RunStore(tmp_path / "t")


def test_render_doc_escapes_html_and_sets_weights():
    html = datasets.render_doc("a<b", "x & <script>", {"title_weight": 3.0, "body_weight": 0.5})
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert 'data-pagefind-weight="3.0"' in html and 'data-pagefind-weight="0.5"' in html


def test_prepare_writes_only_the_site(tmp_path):
    cfg, store = make(tmp_path, "cranfield", "docs.max_docs=2")
    with mock.patch("ir_datasets.load", return_value=fake_dataset()):
        counts = datasets.prepare(cfg, store, [], log=lambda m: None)

    assert counts == {"documents": 2}
    assert sorted(p.name for p in store.site.glob("*.html")) == ["d1.html", "d2.html", "index.html"]
    assert 'data-pagefind-ignore' in (store.site / "index.html").read_text()
    assert not list(store.root.rglob("qrels*")) and not list(store.root.rglob("queries*"))


def test_document_representation_transforms_the_indexed_text(tmp_path):
    cfg, store = make(tmp_path, "cranfield")
    with mock.patch("ir_datasets.load", return_value=fake_dataset()):
        datasets.prepare(cfg, store, ["lowercase", {"first": 1}], log=lambda m: None)
    page = (store.site / "d1.html").read_text()
    assert "<p data-pagefind-weight=\"1.0\">text</p>" in page


def test_qrels_and_queries_are_not_filtered_by_the_indexed_documents():
    cfg = C.load_config(None, ["docs.max_docs=2"], dataset="cranfield", name="t")
    with mock.patch("ir_datasets.load", return_value=fake_dataset()):
        assert datasets.load_qrels(cfg) == {"1": {"d1": 1}, "2": {"d3": 2}, "3": {"d2": 0}}
        assert datasets.load_queries(cfg) == [("1", "query 1 x"), ("2", "query 2 x"), ("3", "query 3 x")]


def test_only_judged_queries_are_used():
    ds = fake_dataset()
    ds.queries_iter = lambda: iter([SimpleNamespace(query_id=q, text=f"q{q}") for q in ("1", "9")])
    cfg = C.load_config(None, [], dataset="cranfield", name="t")
    with mock.patch("ir_datasets.load", return_value=ds):
        assert datasets.load_queries(cfg) == [("1", "q1")]


def test_plain_ids_do_not_import_lsr_benchmark(tmp_path):
    cfg, store = make(tmp_path, "cranfield")
    sys.modules.pop("lsr_benchmark", None)
    with mock.patch("ir_datasets.load", return_value=fake_dataset()) as load:
        datasets.prepare(cfg, store, [], log=lambda m: None)
    load.assert_called_with("cranfield")
    assert "lsr_benchmark" not in sys.modules


def test_lsr_datasets_are_read_from_the_local_copy_made_on_the_host(tmp_path):
    cfg, store = make(tmp_path, "lsr-benchmark/trec-28-x-training")
    local = tira.local_dir(cfg)
    local.mkdir(parents=True)
    for name in tira.FILES:
        (local / name).write_text("")
    fake = mock.Mock()
    with mock.patch.dict(sys.modules, {"lsr_benchmark": fake}), \
         mock.patch("ir_datasets.load", return_value=fake_dataset()) as load:
        datasets.prepare(cfg, store, [], log=lambda m: None)
    fake.register_to_ir_datasets.assert_called_once_with(str(local))
    load.assert_called_with(str(local))


def test_lsr_datasets_are_never_downloaded_inside_the_container(tmp_path):
    cfg, store = make(tmp_path, "lsr-benchmark/trec-28-x-training")
    with mock.patch.dict(sys.modules, {"lsr_benchmark": mock.Mock()}), pytest.raises(tira.TiraError, match="host"):
        datasets.prepare(cfg, store, [], log=lambda m: None)


@pytest.mark.parametrize("doc_id", ["plain", "with/slash", "sp ace"])
def test_file_names_round_trip_to_doc_ids(tmp_path, doc_id):
    from urllib.parse import quote

    assert datasets.doc_id_from_url("/" + quote(doc_id, safe="") + ".html") == doc_id


def sample_inputs():
    corpus = [f"d{i}" for i in range(100)]
    qrels = {f"q{q}": {f"d{q * 10 + j}": (1 if j % 3 == 0 else 0) for j in range(10)} for q in range(5)}  # d0..d49 judged
    return corpus, qrels


def test_sample_is_nested_seeded_and_mixes_judged_and_unjudged():
    corpus, qrels = sample_inputs()
    small = datasets.sample_doc_ids(corpus, qrels, 20, seed=1, judged_share=0.5)
    large = datasets.sample_doc_ids(corpus, qrels, 40, seed=1, judged_share=0.5)
    judged = {d for docs in qrels.values() for d in docs}
    assert len(small) == 20 and len(large) == 40 and small <= large
    assert len(small & judged) == 10 and len(large & judged) == 20
    assert datasets.sample_doc_ids(corpus, qrels, 20, seed=1, judged_share=0.5) == small
    assert datasets.sample_doc_ids(corpus, qrels, 20, seed=2, judged_share=0.5) != small


def test_sample_balances_judged_documents_over_queries_and_clamps_to_the_corpus():
    corpus, qrels = sample_inputs()
    sample = datasets.sample_doc_ids(corpus, qrels, 10, judged_share=1.0)
    assert all(sample & set(docs) for docs in qrels.values())  # every query keeps a judged document
    assert datasets.sample_doc_ids(corpus, qrels, 500) == set(corpus)
    # more judged documents requested than exist: the remainder is filled with unjudged ones
    assert len(datasets.sample_doc_ids(corpus, qrels, 80, judged_share=1.0)) == 80


def test_restrict_qrels_drops_queries_without_relevant_documents():
    qrels = {"1": {"a": 1, "b": 0}, "2": {"a": 0, "c": 2}, "3": {"c": 1}}
    assert datasets.restrict_qrels(qrels, {"a", "b"}) == {"1": {"a": 1, "b": 0}}


def test_prepare_writes_only_the_sampled_documents(tmp_path):
    cfg, store = make(tmp_path, "cranfield", "docs.sample.size=2", "docs.sample.judged_share=1.0")
    with mock.patch("ir_datasets.load", return_value=fake_dataset()):
        datasets.prepare(cfg, store, [], log=lambda m: None)
    assert len(datasets.site_doc_ids(store.site)) == 2


def test_sample_reserves_min_relevant_documents_for_every_query():
    corpus = [f"d{i}" for i in range(1000)]
    qrels = {f"q{q}": {f"d{q * 100 + j}": int(j < 50) for j in range(100)} for q in range(5)}
    qrels["few"] = {"d900": 1, "d901": 1, "d902": 0}
    sample = datasets.sample_doc_ids(corpus, qrels, 60, judged_share=0.1, min_relevant=10)
    relevant = {q: {d for d, r in docs.items() if r} for q, docs in qrels.items()}
    assert all(len(rel & sample) >= min(10, len(rel)) for rel in relevant.values())
    assert len(sample) == 60
    assert sample <= datasets.sample_doc_ids(corpus, qrels, 120, judged_share=0.1, min_relevant=10)
    assert set(datasets.restrict_qrels(qrels, sample, 10)) == {f"q{q}" for q in range(5)}


def test_sample_ids_and_qrels_are_persisted_and_reused(tmp_path):
    cfg, store = make(tmp_path, "cranfield", "docs.sample.size=2", "docs.sample.judged_share=1.0", "eval.restrict_qrels=true")
    with mock.patch("ir_datasets.load", return_value=fake_dataset()) as load:
        datasets.prepare(cfg, store, [], log=lambda m: None)
        folder = C.sample_dir(cfg)
        ids = (folder / "doc_ids.txt").read_text().splitlines()
        assert ids == sorted(datasets.site_doc_ids(store.site)) and len(ids) == 2
        kept = {tuple(line.split()[::2]) for line in (folder / "qrels.txt").read_text().splitlines()}
        assert kept and all(doc in ids for _, doc in kept)
        assert json.loads((folder / "sample.json").read_text())["documents"] == 2
        assert [q for q, _ in datasets.load_queries(cfg)] == sorted({q for q, _ in kept})

        load.reset_mock()
        assert datasets.ensure_sample(cfg)[0] == set(ids)
        load.assert_not_called()  # read from the files

        changed = C.load_config(None, [f"output={tmp_path}", "docs.sample.size=1"], dataset="cranfield", name="t")
        assert len(datasets.ensure_sample(changed)[0]) == 1  # other parameters: sampled again


def test_local_tira_directory_is_loaded(tmp_path):
    import gzip

    (tmp_path / "queries.jsonl").write_text('{"qid": "1", "query": "erfurt"}\n')
    (tmp_path / "qrels.txt").write_text("1 0 d1 1\n")
    with gzip.open(tmp_path / "corpus.jsonl.gz", "wt") as f:
        f.write('{"docno": "d1", "text": "Erfurt\\n\\nA city"}\n')
    cfg = C.load_config(None, [f"output={tmp_path}"], dataset=str(tmp_path), name="t")
    assert [d.doc_id for d in datasets.load(cfg).docs_iter()] == ["d1"]
    assert datasets.load_queries(cfg) == [("1", "erfurt")]
    assert datasets.load_qrels(cfg) == {"1": {"d1": 1}}
