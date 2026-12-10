"""Effectiveness evaluation of TREC run files with pytrec_eval."""

import csv
from collections import defaultdict


def load_run(path):
    run = defaultdict(dict)
    with open(path, encoding="utf-8") as f:
        for line in f:
            qid, _, docid, _, score, _ = line.split()
            run[qid][docid] = float(score)
    return dict(run)


def evaluate(qrels, run, metrics):
    """Mean of each metric over *all* judged queries; queries without results score 0."""
    import pytrec_eval

    evaluator = pytrec_eval.RelevanceEvaluator(qrels, set(metrics))
    per_query = evaluator.evaluate({q: d for q, d in run.items() if q in qrels and d})
    n = len(qrels)

    result = {}
    for metric in metrics:
        keys = {k for scores in per_query.values() for k in scores if k.startswith(metric)}
        for key in sorted(keys) or [metric]:
            result[key] = sum(s.get(key, 0.0) for s in per_query.values()) / n if n else 0.0
    result["queries_judged"] = n
    result["queries_with_results"] = len(per_query)
    return result


def evaluate_run_dir(root, qrels, metrics, log=print):
    """Evaluate every run file; merge into metrics/<cfg>.json and write summary.csv.

    `qrels` is a dict or a function of the variant's store (for qrels restricted to the indexed documents)."""
    rows = []
    for doc_rep, query_rep in root.variants():
        store = root.variant(doc_rep, query_rep)
        for run_file in sorted(store.runs.glob("*.trec")):
            name = run_file.stem
            eff = evaluate(qrels(store) if callable(qrels) else qrels, load_run(run_file), metrics)
            mpath = store.metrics_path(name)
            store.metrics.mkdir(parents=True, exist_ok=True)
            data = store.read_json(mpath, {})
            data["effectiveness"] = eff
            store.write_json(mpath, data)
            log(
                f"[{doc_rep}/{query_rep}] {name}: "
                + " ".join(f"{k}={v:.4f}" for k, v in eff.items() if isinstance(v, float))
                + f" ({eff['queries_with_results']}/{eff['queries_judged']} queries with results)"
            )
            rows.append((doc_rep, query_rep, name))
    write_summary(root)
    return rows


def flatten(name, data):
    row = {"doc_rep": data.get("doc_rep"), "query_rep": data.get("query_rep"), "config": name}
    row.update({f"ranking.{k}": v for k, v in data.get("ranking", {}).items()})
    row.update(data.get("effectiveness", {}))
    for mode in ("isolated", "cached"):
        m = data.get(mode)
        if not m:
            continue
        row[f"{mode}.qps"] = m["throughput_qps"]
        row[f"{mode}.p50_ms"] = m["latency_ms"]["total"]["p50"]
        row[f"{mode}.p95_ms"] = m["latency_ms"]["total"]["p95"]
        row[f"{mode}.avg_kb"] = m["bytes"]["total"]["avg"] / 1000
        row[f"{mode}.empty_queries"] = m["empty_queries"]
    return row


def collect_rows(root):
    rows = []
    for doc_rep, query_rep in root.variants():
        store = root.variant(doc_rep, query_rep)
        index = store.index_info() or {}
        for path in store.metric_files():
            row = flatten(path.stem, store.read_json(path))
            row["doc_rep"], row["query_rep"] = doc_rep, query_rep
            row["index_time_ms"] = index.get("index_time_ms")
            row["index_size_bytes"] = index.get("index_size_bytes")
            rows.append(row)
    return rows


def write_summary(store):
    rows = collect_rows(store)
    if not rows:
        return
    fields = list(dict.fromkeys(k for r in rows for k in r))
    with open(store.root / "summary.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
