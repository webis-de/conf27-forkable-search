"""Cached, re-runnable pipeline stages: build -> query -> eval.

An experiment is the cross product of document representations (one index each),
query representations and ranking configs.
"""

import asyncio

from . import config as C
from .datasets import ensure_sample, load_qrels, load_queries, prepare, restrict_qrels, site_doc_ids
from .evaluation import evaluate_run_dir
from .indexing import build_index
from .querying import run_all, write_run
from .runstore import RunStore
from .transforms import make_query_pipeline


def open_store(cfg, doc_rep="raw", query_rep="raw", repetition=1):
    """One repetition's directory narrowed to one variant; its sites live in the shared sites directory."""
    return RunStore(C.rep_dir(cfg, repetition), doc_rep, query_rep, lambda rep: C.site_dir(cfg, rep))


def build_one(cfg, doc_rep, force=False, log=print, repetition=1):
    """Build the index of one document representation; returns its store."""
    store = open_store(cfg, doc_rep, repetition=repetition)
    wanted = C.index_hash(cfg, doc_rep)
    store.root.mkdir(parents=True, exist_ok=True)
    shared = store.read_json(store.site.parent / "index.json")
    if not force and shared and shared.get("hash") == wanted and (store.site / "pagefind").exists():
        mine = store.index_info()
        if not mine or mine.get("hash") != wanted:
            store.clear_results()  # results of an earlier index of this representation are stale
            store.write_index_info(shared)
        log(f"[{doc_rep}] index up to date ({store.site})")
        return store
    log(f"[{doc_rep}] building index")
    store.write_manifest(cfg)
    counts = prepare(cfg, store, cfg["docs"]["representations"][doc_rep], log)
    stats = build_index(store, log)
    store.clear_results()  # a new index invalidates earlier query results
    store.write_index_info({"hash": wanted, **counts, **stats})
    return store


def build(cfg, force=False, log=print):
    for repetition in range(1, cfg["repetitions"] + 1):
        for doc_rep, _ in C.doc_reps(cfg):
            build_one(cfg, doc_rep, force and repetition == 1, log, repetition)
    return open_store(cfg)


def query(cfg, force=False, rebuild=False, log=print):
    root = open_store(cfg)
    queries = load_queries(cfg)
    if cfg["query"]["limit"] is not None:
        queries = queries[: cfg["query"]["limit"]]

    for repetition in range(1, cfg["repetitions"] + 1):
        if cfg["repetitions"] > 1:
            log(f"[repetition {repetition}/{cfg['repetitions']}]")
        for doc_rep, _ in C.doc_reps(cfg):
            # the shared site is rebuilt at most once, in the first repetition
            index = build_one(cfg, doc_rep, rebuild and repetition == 1, log, repetition)
            for query_rep, steps in C.query_reps(cfg):
                _query_variant(cfg, index.variant(doc_rep, query_rep), queries, steps, force, log)
    return root


def _query_variant(cfg, store, queries, steps, force, log):
    tag = f"{store.doc_rep}/{store.query_rep}"
    todo = []
    for ranking in C.ranking_grid(cfg):
        name = C.ranking_name(ranking)
        wanted = C.query_hash(cfg, store.doc_rep, store.query_rep, ranking)
        data = store.read_json(store.metrics_path(name), {})
        if not force and data.get("hash") == wanted and store.run_path(name).exists():
            log(f"[{tag}] [{name}] cached")
        else:
            todo.append(ranking)
    if not todo:
        return

    rewrite = make_query_pipeline(steps)
    triples = [(qid, text, rewrite(text)) for qid, text in queries]
    total = len(todo) * len(cfg["query"]["modes"]) * len(triples)
    done = {"n": 0}

    def progress():
        done["n"] += 1
        if done["n"] % 25 == 0 or done["n"] == total:
            log(f"  {done['n']}/{total} queries")

    def on_config(ranking, metrics, measurements):
        name = C.ranking_name(ranking)
        store.ensure()
        write_run(store.run_path(name), measurements)
        store.write_json(
            store.metrics_path(name),
            {
                "hash": C.query_hash(cfg, store.doc_rep, store.query_rep, ranking),
                "doc_rep": store.doc_rep,
                "query_rep": store.query_rep,
                "ranking": ranking,
                **metrics,
            },
        )
        log(f"[{tag}] [{name}] done")

    log(f"[{tag}] querying {len(triples)} queries x {len(todo)} configs x {cfg['query']['modes']}")
    store.write_manifest(cfg)
    asyncio.run(run_all(store.site, triples, todo, cfg, on_config, progress))


def evaluate(cfg, log=print):
    """Score every existing repetition of this host; returns the evaluated (doc rep, query rep, config) triples."""
    qrels = load_qrels(cfg)
    if cfg["eval"]["restrict_qrels"] and cfg["docs"]["sample"]:
        qrels = ensure_sample(cfg, log)[1]
    elif cfg["eval"]["restrict_qrels"]:
        full = qrels
        qrels = lambda store: restrict_qrels(full, site_doc_ids(store.site))  # noqa: E731
    rows = []
    for repetition in C.existing_reps(cfg):
        rows += evaluate_run_dir(open_store(cfg, repetition=repetition), qrels, cfg["eval"]["metrics"], log)
    return rows


def run(cfg, force=False, log=print):
    query(cfg, force=force, rebuild=force, log=log)
    return evaluate(cfg, log)
