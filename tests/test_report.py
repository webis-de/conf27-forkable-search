import json

import pytest

from forkbench import report
from forkbench.evaluation import flatten
from forkbench.runstore import RunStore


def make_run(root, name, map_value, repetition=1):
    root_store = RunStore(root / "host" / f"rep-{repetition}")
    store = root_store.variant("raw", "raw")
    store.ensure()
    root_store.variant("raw", "raw").write_index_info({"hash": "h", "index_time_ms": 5, "index_size_bytes": 7})
    mode = {
        "throughput_qps": 2.0,
        "empty_queries": 1,
        "latency_ms": {"total": {"p50": 10.0, "p95": 20.0}},
        "bytes": {"total": {"avg": 3000.0}},
    }
    store.write_json(
        store.metrics_path("default"),
        {
            "ranking": {},
            "isolated": mode,
            "effectiveness": {"map": map_value, "queries_judged": 4, "queries_with_results": 2},
        },
    )
    return root_store


def test_flatten_extracts_headline_numbers():
    row = flatten("cfg", {
        "ranking": {"pageLength": 0.5},
        "isolated": {
            "throughput_qps": 2.0, "empty_queries": 1,
            "latency_ms": {"total": {"p50": 10.0, "p95": 20.0}},
            "bytes": {"total": {"avg": 3000.0}},
        },
        "effectiveness": {"map": 0.1},
    })
    assert row["ranking.pageLength"] == 0.5
    assert row["map"] == 0.1
    assert row["isolated.avg_kb"] == 3.0
    assert row["isolated.p95_ms"] == 20.0


def test_report_compares_runs_in_all_formats(tmp_path):
    make_run(tmp_path / "a", "a", 0.25)
    make_run(tmp_path / "b", "b", 0.5)
    rows = report.gather([tmp_path / "a", tmp_path / "b"])
    cols = report.pick_columns(rows, None)

    assert cols[:5] == ["run", "doc_rep", "query_rep", "config", "map"]  # effectiveness metrics come first
    assert "queries_judged" in cols and "index_time_ms" in cols

    csv_out = report.render(rows, cols, "csv").splitlines()
    assert csv_out[0].startswith("run,doc_rep,query_rep,config,map")
    assert csv_out[1].startswith("a,raw,raw,default,0.2500")
    assert csv_out[2].startswith("b,raw,raw,default,0.5000")

    md = report.render(rows, ["run", "map"], "md").splitlines()
    assert md[0] == "| run | map |" and md[1] == "|---|---|"

    table = report.render(rows, ["run", "map"], "table").splitlines()
    assert table[0].split() == ["run", "map"] and len(table) == 4


def test_repetitions_are_averaged_unless_asked_not_to(tmp_path):
    make_run(tmp_path / "a", "a", 0.2, repetition=1)
    make_run(tmp_path / "a", "a", 0.4, repetition=2)
    (row,) = report.gather([tmp_path / "a"])
    assert row["map"] == pytest.approx(0.3) and row["repetitions"] == 2 and row["map_std"] > 0
    assert "repetitions" in report.pick_columns([row], None)
    assert "map_std" not in report.pick_columns([row], None)
    rows = report.gather([tmp_path / "a"], per_repetition=True)
    assert [r["repetition"] for r in rows] == [1, 2]
    assert report.gather([tmp_path / "a"], host="other") == []


def test_explicit_columns_are_respected(tmp_path):
    make_run(tmp_path / "a", "a", 0.25)
    rows = report.gather([tmp_path / "a"])
    assert report.pick_columns(rows, ["map"]) == ["map"]
    assert json.loads(json.dumps(rows))  # rows are plain JSON-able data
