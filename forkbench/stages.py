"""Cached, re-runnable pipeline stages: build -> query -> eval."""

import asyncio

from . import config as C
from .datasets import prepare, read_queries
from .evaluation import evaluate_run_dir
from .indexing import build_index
from .querying import run_all, write_run
from .runstore import RunStore


def build(cfg, force=False, log=print):
    store = RunStore(C.run_dir(cfg))
    wanted = C.index_hash(cfg)
    info = store.index_info()
    if not force and info and info.get("hash") == wanted and (store.site / "pagefind").exists():
        log(f"index up to date ({store.root})")
        return store
    store.ensure()
    store.write_manifest(cfg)
    counts = prepare(cfg, store, log)
    stats = build_index(store, log)
    store.write_index_info({"hash": wanted, **counts, **stats})
    # a new index invalidates earlier query results
    for old in list(store.runs.glob("*.trec")) + store.metric_files():
        old.unlink()
    return store


def query(cfg, force=False, rebuild=False, log=print):
    store = build(cfg, force=rebuild, log=log)
    queries = read_queries(store.queries_path)
    if cfg["query"]["limit"] is not None:
        queries = queries[: cfg["query"]["limit"]]

    todo = []
    for ranking in C.ranking_grid(cfg):
        name = C.ranking_name(ranking)
        data = store.read_json(store.metrics_path(name), {})
        if not force and data.get("hash") == C.query_hash(cfg, ranking) and store.run_path(name).exists():
            log(f"[{name}] cached")
        else:
            todo.append(ranking)
    if not todo:
        return store

    total = len(todo) * len(cfg["query"]["modes"]) * len(queries)
    done = {"n": 0}

    def progress():
        done["n"] += 1
        if done["n"] % 25 == 0 or done["n"] == total:
            log(f"  {done['n']}/{total} queries")

    def on_config(ranking, metrics, measurements):
        name = C.ranking_name(ranking)
        write_run(store.run_path(name), measurements)
        store.write_json(
            store.metrics_path(name),
            {"hash": C.query_hash(cfg, ranking), "ranking": ranking, **metrics},
        )
        log(f"[{name}] done")

    log(
        f"querying {len(queries)} queries x {len(todo)} configs x {cfg['query']['modes']} "
        f"(strategy: {cfg['query']['strategy']})"
    )
    store.write_manifest(cfg)
    asyncio.run(run_all(store.site, queries, todo, cfg, on_config, progress))
    return store


def evaluate(cfg, log=print):
    store = RunStore(C.run_dir(cfg))
    return evaluate_run_dir(store, cfg["eval"]["metrics"], log)


def run(cfg, force=False, log=print):
    query(cfg, force=force, rebuild=force, log=log)
    return evaluate(cfg, log)
