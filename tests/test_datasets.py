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
