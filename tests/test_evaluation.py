from forkbench.datasets import doc_id_from_url
from forkbench.evaluation import evaluate


def test_queries_without_results_count_as_zero():
    qrels = {"1": {"a": 1}, "2": {"b": 1}}
    run = {"1": {"a": 1.0}}
    res = evaluate(qrels, run, ["map"])
    assert res["map"] == 0.5
    assert res["queries_judged"] == 2
    assert res["queries_with_results"] == 1


def test_cut_metrics_are_reported_by_name():
    res = evaluate({"1": {"a": 1}}, {"1": {"a": 1.0}}, ["ndcg_cut_10"])
    assert res["ndcg_cut_10"] == 1.0


def test_doc_id_from_url():
    assert doc_id_from_url("/170.html") == "170"
    assert doc_id_from_url("/a%2Fb.html") == "a/b"
    assert doc_id_from_url("/170/") == "170"
