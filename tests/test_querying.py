import urllib.request

from forkbench import querying


def measurement(qid, n_results, total_ms, total_bytes):
    return {
        "qid": qid, "query": "q", "search_query": "q",
        "search_ms": total_ms / 2, "data_ms": total_ms / 2, "total_ms": total_ms,
        "search_bytes": total_bytes // 2, "data_bytes": total_bytes // 2,
        "total_bytes": total_bytes,
        "results": [{"url": f"/d{i}.html", "score": 1.0 / (i + 1)} for i in range(n_results)],
    }


def test_percentile_and_summarize():
    assert querying.percentile([], 0.95) == 0.0
    assert querying.percentile([5, 1, 3, 2, 4], 0.5) == 3
    s = querying.summarize([1.0, 2.0, 3.0, 4.0])
    assert s["avg"] == 2.5 and s["p50"] == 2.5 and s["p99"] == 3.0
    assert querying.summarize([])["avg"] == 0.0


def test_build_metrics_counts_empty_queries_and_throughput():
    ms = [measurement("1", 2, 10, 1000), measurement("2", 0, 30, 3000)]
    m = querying.build_metrics("cached", {"pageLength": 1}, 500, 2.0, ms)
    assert m["query_count"] == 2
    assert m["total_results"] == 2
    assert m["empty_queries"] == 1
    assert m["throughput_qps"] == 1.0
    assert m["page_start_bytes"] == 500
    assert m["latency_ms"]["total"]["avg"] == 20.0
    assert m["bytes"]["total"]["avg"] == 2000.0
    assert [q["n_results"] for q in m["per_query"]] == [2, 0]


def test_write_run_produces_trec_format(tmp_path):
    ms = [measurement("7", 2, 1, 1), measurement("8", 0, 1, 1)]
    ms[0]["results"][0]["url"] = "/a%2Fb.html"
    path = tmp_path / "x.trec"
    querying.write_run(path, ms)
    assert path.read_text().splitlines() == [
        "7 Q0 a/b 1 1.0 pagefind",
        "7 Q0 d1 2 0.5 pagefind",
    ]


def test_serve_serves_files_with_content_length(tmp_path):
    (tmp_path / "index.html").write_text("hello")
    with querying.serve(tmp_path) as base:
        with urllib.request.urlopen(base + "/index.html") as r:
            assert r.read() == b"hello"
            assert r.headers["Content-Length"] == "5"
