import asyncio

import pytest

from forkbench import config as C
from forkbench import stages


@pytest.fixture
def pipeline(monkeypatch, tmp_path):
    """Replace the slow parts (dataset export, pagefind, browser) with fakes and count calls."""
    calls = {"prepare": 0, "index": 0, "run_all": [], }

    def fake_prepare(cfg, store, log=print):
        calls["prepare"] += 1
        store.ensure()
        store.site.mkdir(parents=True, exist_ok=True)
        store.qrels_path.write_text("1 0 d1 1\n2 0 d2 1\n3 0 d3 1\n")
        store.queries_path.write_text("1\tfoo\n2\tbar\n3\tbaz\n")
        return {"documents": 3, "qrels": 3, "queries": 3}

    def fake_index(store, log=print):
        calls["index"] += 1
        (store.site / "pagefind").mkdir(exist_ok=True)
        return {"index_time_ms": 1, "index_size_bytes": 2}

    async def fake_run_all(site_dir, queries, rankings, cfg, on_config, progress):
        calls["run_all"].append({"queries": list(queries), "rankings": list(rankings)})
        for ranking in rankings:
            measurements = [
                {"qid": "1", "results": [{"url": "/d1.html", "score": 1.0}]},
                {"qid": "2", "results": []},
            ]
            metrics = {
                "cached": {
                    "throughput_qps": 1.0,
                    "empty_queries": 1,
                    "latency_ms": {"total": {"p50": 1.0, "p95": 2.0}},
                    "bytes": {"total": {"avg": 10.0}},
                }
            }
            on_config(ranking, metrics, measurements)

    monkeypatch.setattr(stages, "prepare", fake_prepare)
    monkeypatch.setattr(stages, "build_index", fake_index)
    monkeypatch.setattr(stages, "run_all", fake_run_all)

    def make_cfg(*overrides):
        return C.load_config(
            None, [f"output={tmp_path}", *overrides], dataset="x", name="t"
        )

    calls["cfg"] = make_cfg
    return calls


def quiet(msg):
    pass


def test_build_is_cached_and_invalidated_by_doc_changes(pipeline):
    cfg = pipeline["cfg"]()
    stages.build(cfg, log=quiet)
    stages.build(cfg, log=quiet)
    assert pipeline["prepare"] == 1

    stages.build(pipeline["cfg"]("docs.max_docs=5"), log=quiet)
    assert pipeline["prepare"] == 2

    stages.build(pipeline["cfg"]("docs.max_docs=5"), force=True, log=quiet)
    assert pipeline["prepare"] == 3


def test_new_index_removes_stale_results(pipeline):
    cfg = pipeline["cfg"]()
    store = stages.query(cfg, log=quiet)
    assert list(store.runs.glob("*.trec"))

    stages.build(pipeline["cfg"]("docs.max_docs=5"), log=quiet)
    assert not list(store.runs.glob("*.trec"))
    assert not store.metric_files()


def test_query_results_are_cached_per_config(pipeline):
    cfg = pipeline["cfg"]("ranking.pageLength=0.5,0.85")
    stages.query(cfg, log=quiet)
    assert len(pipeline["run_all"]) == 1
    assert len(pipeline["run_all"][0]["rankings"]) == 2

    stages.query(cfg, log=quiet)
    assert len(pipeline["run_all"]) == 1  # everything cached

    # one new config -> only that config is queried
    stages.query(pipeline["cfg"]("ranking.pageLength=0.5,0.85,1.0"), log=quiet)
    assert pipeline["run_all"][1]["rankings"] == [{"pageLength": 1.0}]

    stages.query(cfg, force=True, log=quiet)
    assert len(pipeline["run_all"]) == 3
    assert pipeline["prepare"] == 1  # --force on query does not rebuild the index


def test_changing_the_strategy_requeries_without_rebuilding(pipeline):
    stages.query(pipeline["cfg"](), log=quiet)
    stages.query(pipeline["cfg"]("query.strategy=stopwords"), log=quiet)
    assert len(pipeline["run_all"]) == 2
    assert pipeline["prepare"] == 1


def test_query_limit_is_applied(pipeline):
    stages.query(pipeline["cfg"]("query.limit=2"), log=quiet)
    assert [q[0] for q in pipeline["run_all"][0]["queries"]] == ["1", "2"]


def test_run_evaluates_and_writes_summary(pipeline):
    cfg = pipeline["cfg"]()
    stages.run(cfg, log=quiet)

    store = stages.RunStore(C.run_dir(cfg))
    data = store.read_json(store.metrics_path("default"))
    # q1 perfect, q2 empty, q3 never returned -> 1/3
    assert data["effectiveness"]["map"] == pytest.approx(1 / 3)
    assert data["effectiveness"]["queries_judged"] == 3
    assert data["effectiveness"]["queries_with_results"] == 1
    assert data["hash"] == C.query_hash(cfg, {})
    assert (store.root / "summary.csv").exists()
    assert (store.root / "manifest.json").exists()
