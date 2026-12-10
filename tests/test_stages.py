import asyncio

import pytest

from forkbench import config as C
from forkbench import stages


@pytest.fixture
def pipeline(monkeypatch, tmp_path):
    """Replace the slow parts (dataset export, pagefind, browser) with fakes and count calls."""
    calls = {"prepare": 0, "index": 0, "run_all": [], "steps": []}

    def fake_prepare(cfg, store, steps, log=print):
        calls["prepare"] += 1
        calls["steps"].append((store.doc_rep, steps))
        store.ensure()
        store.site.mkdir(parents=True, exist_ok=True)
        return {"documents": 3}

    def fake_index(store, log=print):
        calls["index"] += 1
        (store.site / "pagefind").mkdir(exist_ok=True)
        return {"index_time_ms": 1, "index_size_bytes": 2}

    async def fake_run_all(site_dir, queries, rankings, cfg, on_config, progress):
        calls["run_all"].append({"site": site_dir, "queries": list(queries), "rankings": list(rankings)})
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
    monkeypatch.setattr(stages, "load_queries", lambda cfg: [("1", "what is foo"), ("2", "bar"), ("3", "baz")])
    monkeypatch.setattr(stages, "load_qrels", lambda cfg: {"1": {"d1": 1}, "2": {"d2": 1}, "3": {"d3": 1}})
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
    store = stages.query(cfg, log=quiet).variant("raw", "raw")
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


def test_query_representations_share_one_index(pipeline):
    cfg = pipeline["cfg"]("query.representations.raw=[]", "query.representations.nostop=[stopwords]")
    stages.query(cfg, log=quiet)
    assert pipeline["prepare"] == 1
    raw, nostop = pipeline["run_all"]
    assert raw["queries"][0] == ("1", "what is foo", "what is foo")
    assert nostop["queries"][0] == ("1", "what is foo", "foo")
    assert nostop["queries"][1] == ("2", "bar", "bar")


def test_adding_a_query_representation_only_runs_the_new_one(pipeline):
    stages.query(pipeline["cfg"](), log=quiet)
    cfg = pipeline["cfg"]("query.representations.raw=[]", "query.representations.nostop=[stopwords]")
    stages.query(cfg, log=quiet)
    assert len(pipeline["run_all"]) == 2
    assert pipeline["prepare"] == 1


def test_each_document_representation_gets_its_own_index(pipeline):
    args = ("docs.representations.raw=[]", "docs.representations.first=[{first: 3}]")
    store = stages.query(pipeline["cfg"](*args), log=quiet)
    assert pipeline["steps"] == [("raw", []), ("first", [{"first": 3}])]
    assert {run["site"].parent.name.rsplit("-", 1)[0] for run in pipeline["run_all"]} == {"raw", "first"}
    assert store.variants() == [("first", "raw"), ("raw", "raw")]

    # changing one document representation rebuilds only that index and drops only its results
    changed = ("docs.representations.raw=[]", "docs.representations.first=[{first: 4}]")
    stages.query(pipeline["cfg"](*changed), log=quiet)
    assert pipeline["steps"][2:] == [("first", [{"first": 4}])]
    assert len(pipeline["run_all"]) == 3


def test_query_limit_is_applied(pipeline):
    stages.query(pipeline["cfg"]("query.limit=2"), log=quiet)
    assert [q[0] for q in pipeline["run_all"][0]["queries"]] == ["1", "2"]


def test_run_evaluates_and_writes_summary(pipeline):
    cfg = pipeline["cfg"]()
    stages.run(cfg, log=quiet)

    store = stages.open_store(cfg)
    data = store.read_json(store.metrics_path("default"))
    # q1 perfect, q2 empty, q3 never returned -> 1/3
    assert data["effectiveness"]["map"] == pytest.approx(1 / 3)
    assert data["effectiveness"]["queries_judged"] == 3
    assert data["effectiveness"]["queries_with_results"] == 1
    assert data["hash"] == C.query_hash(cfg, "raw", "raw", {})
    assert (data["doc_rep"], data["query_rep"]) == ("raw", "raw")
    assert (store.root / "summary.csv").exists()
    assert (store.root / "manifest.json").exists()
    assert store.root == C.run_dir(cfg) / cfg["host"] / "rep-1"


def test_experiments_share_sites_with_identical_setups(pipeline, tmp_path):
    stages.build(pipeline["cfg"](), log=quiet)
    other = C.load_config(None, [f"output={tmp_path / 'other'}"], dataset="x", name="second")
    stages.build(other, log=quiet)
    assert pipeline["prepare"] == 1  # the second experiment reuses the site
    assert stages.open_store(other).index_info()["site"] == str(C.site_dir(other, "raw"))
    assert C.site_dir(other, "raw") != C.site_dir(pipeline["cfg"]("docs.max_docs=5"), "raw")


def test_repetitions_get_their_own_directories_and_extend_incrementally(pipeline):
    stages.run(pipeline["cfg"]("repetitions=2", "host=box"), log=quiet)
    assert len(pipeline["run_all"]) == 2 and pipeline["prepare"] == 1  # the site is built once
    cfg = pipeline["cfg"]("repetitions=3", "host=box")
    assert C.existing_reps(cfg) == [1, 2]
    assert [r for r in stages.run(cfg, log=quiet)] and C.existing_reps(cfg) == [1, 2, 3]
    assert len(pipeline["run_all"]) == 3  # only the new repetition was measured
    assert (C.run_dir(cfg) / "box" / "rep-3" / "summary.csv").exists()


def test_host_defaults_to_the_forkbench_host_variable(monkeypatch):
    monkeypatch.setenv("FORKBENCH_HOST", "my server/1")
    assert C.load_config(None, [], dataset="x")["host"] == "my-server-1"
    assert C.load_config(None, ["host=other"], dataset="x")["host"] == "other"
