"""Turn an ir_datasets collection (or a local TIRA dataset directory) into a static HTML site; queries and qrels are read from the collection on demand."""

import gzip
import html
import json
import random
import shutil
from collections import defaultdict
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import quote, unquote

from . import config as C
from . import tira
from .transforms import make_pipeline

LANDING_PAGE = (
    '<!DOCTYPE html><html lang="en"><head><meta charset="UTF-8"><title>forkbench</title></head>'
    "<body data-pagefind-ignore></body></html>\n"
)


def query_text(q):
    for field in ("text", "title", "query", "description", "all"):
        value = getattr(q, field, None)
        if value:
            return " ".join(value.split())
    raise ValueError(f"No usable query text field in {type(q).__name__}")


def is_local_tira(name):
    """A directory in the TIRA dataset layout (corpus.jsonl.gz, queries.jsonl, qrels.txt), e.g. data/tira/wikipedia-film-noir."""
    path = Path(name)
    return path.is_dir() and all((path / f).is_file() for f in tira.FILES)


def load_local_tira(path):
    """docs_iter/queries_iter/qrels_iter of a TIRA dataset directory, whose documents have `docno` and `text`."""
    path = Path(path)

    def docs_iter():
        with gzip.open(path / "corpus.jsonl.gz", "rt", encoding="utf-8") as f:
            for line in f:
                d = json.loads(line)
                yield SimpleNamespace(doc_id=str(d["docno"]), default_text=lambda text=d["text"]: text)

    def queries_iter():
        for line in (path / "queries.jsonl").read_text(encoding="utf-8").splitlines():
            q = json.loads(line)
            yield SimpleNamespace(query_id=str(q["qid"]), text=q["query"])

    def qrels_iter():
        for line in (path / "qrels.txt").read_text(encoding="utf-8").splitlines():
            qid, _, doc_id, relevance = line.split()
            yield SimpleNamespace(query_id=qid, doc_id=doc_id, relevance=int(relevance))

    return SimpleNamespace(docs_iter=docs_iter, queries_iter=queries_iter, qrels_iter=qrels_iter)


def load(cfg):
    """The ir_datasets collection of an experiment (lsr-benchmark datasets must have been downloaded on the host)."""
    if is_local_tira(cfg["dataset"]):
        return load_local_tira(cfg["dataset"])
    import ir_datasets

    if tira.dataset_id(cfg):
        from lsr_benchmark import register_to_ir_datasets

        if tira.is_materialized(cfg):
            local = str(tira.local_dir(cfg))
            register_to_ir_datasets(local)
            return ir_datasets.load(local)
        raise tira.TiraError(
            f"{cfg['dataset']} has not been downloaded from TIRA; run the command from the host (not inside the container)"
        )
    return ir_datasets.load(cfg["dataset"])


def doc_id_from_url(url):
    """Inverse of the file naming used in `prepare`; unquotes repeatedly because some stacks encode the path twice."""
    name = url.split("?")[0].rstrip("/").split("/")[-1]
    if name.endswith(".html"):
        name = name[: -len(".html")]
    for _ in range(3):
        decoded = unquote(name)
        if decoded == name:
            break
        name = decoded
    return name


def load_qrels(cfg):
    qrels = defaultdict(dict)
    for qrel in load(cfg).qrels_iter():
        qrels[str(qrel.query_id)][qrel.doc_id] = int(qrel.relevance)
    return dict(qrels)


def load_queries(cfg):
    """(qid, text) of all queries that have judgements (with a sample and restrict_qrels: that qualify in the sample)."""
    judged = set(ensure_sample(cfg)[1]) if cfg["docs"]["sample"] and cfg["eval"]["restrict_qrels"] else set(load_qrels(cfg))
    return [(str(q.query_id), query_text(q)) for q in load(cfg).queries_iter() if str(q.query_id) in judged]


def sample_doc_ids(corpus_ids, qrels, size, seed=42, judged_share=0.5, min_relevant=0):
    """A seeded subset of `size` corpus documents: `judged_share` of them judged, the rest unjudged.

    Every query first gets `min_relevant` of its relevant documents (all of them if it has fewer); the judged
    documents are then drawn per query in round-robin order (relevant and non-relevant in their natural mix), so
    every query keeps judgements at every size. The subsets are nested: a larger size contains every smaller one.
    """
    rng = random.Random(seed)
    corpus = set(corpus_ids)
    per_query = []
    for qid in sorted(qrels):
        docs = sorted(d for d in qrels[qid] if d in corpus)
        rng.shuffle(docs)
        per_query.append([(d, qrels[qid][d] > 0) for d in docs])
    rng.shuffle(per_query)

    judged, seen = [], set()

    def round_robin(lists):
        for rank in range(max((len(docs) for docs in lists), default=0)):
            for docs in lists:
                if rank < len(docs) and docs[rank] not in seen:
                    seen.add(docs[rank])
                    judged.append(docs[rank])

    round_robin([[d for d, relevant in docs if relevant][:min_relevant] for docs in per_query])
    n_core = len(judged)
    round_robin([[d for d, _ in docs] for docs in per_query])
    unjudged = sorted(corpus - seen)
    rng.shuffle(unjudged)

    size = min(size, len(corpus))
    n_judged = min(max(round(size * judged_share), n_core), len(judged))
    n_judged = max(n_judged, size - len(unjudged))  # not enough unjudged documents: take more judged ones
    return set(judged[:n_judged]) | set(unjudged[: max(size - n_judged, 0)])


def ensure_sample(cfg, log=print):
    """(document ids, qrels) of the sampled corpus, persisted in <output>/<name>/sample/ and reused while unchanged.

    doc_ids.txt has one id per line, qrels.txt the judgements of those documents (TREC format) of the queries that
    keep at least `min_relevant` relevant documents, sample.json the parameters and counts.
    """
    sample = cfg["docs"]["sample"]
    folder = C.sample_dir(cfg)
    meta_path, ids_path, qrels_path = folder / "sample.json", folder / "doc_ids.txt", folder / "qrels.txt"
    params = {"dataset": cfg["dataset"], **sample}
    if meta_path.is_file() and ids_path.is_file() and qrels_path.is_file():
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        if {k: meta.get(k) for k in params} == params:
            qrels = defaultdict(dict)
            for line in qrels_path.read_text(encoding="utf-8").splitlines():
                qid, _, doc_id, relevance = line.split()
                qrels[qid][doc_id] = int(relevance)
            return set(ids_path.read_text(encoding="utf-8").splitlines()), dict(qrels)

    ds = load(cfg)
    qrels = load_qrels(cfg)
    ids = sample_doc_ids((d.doc_id for d in ds.docs_iter()), qrels, **sample)
    kept = restrict_qrels(qrels, ids, sample["min_relevant"])
    folder.mkdir(parents=True, exist_ok=True)
    ids_path.write_text("".join(f"{d}\n" for d in sorted(ids)), encoding="utf-8")
    qrels_path.write_text(
        "".join(f"{q} 0 {d} {r}\n" for q in sorted(kept) for d, r in sorted(kept[q].items())), encoding="utf-8"
    )
    counts = {"documents": len(ids), "queries": len(kept), "judgements": sum(len(v) for v in kept.values())}
    meta_path.write_text(json.dumps({**params, **counts}, indent=2) + "\n", encoding="utf-8")
    log(f"sampled {counts['documents']} documents, {counts['queries']} queries with {counts['judgements']} judgements ({folder})")
    return ids, kept


def site_doc_ids(site):
    """Ids of the documents written to a site by `prepare`."""
    return {doc_id_from_url(p.name) for p in site.glob("*.html") if p.name != "index.html"}


def restrict_qrels(qrels, doc_ids, min_relevant=1):
    """Only the judgements of documents in `doc_ids`; queries left with fewer than `min_relevant` relevant ones are dropped."""
    restricted = {q: {d: r for d, r in docs.items() if d in doc_ids} for q, docs in qrels.items()}
    return {q: docs for q, docs in restricted.items() if sum(r > 0 for r in docs.values()) >= max(min_relevant, 1)}


def render_doc(doc_id, text, docs_cfg):
    title_w, body_w = docs_cfg["title_weight"], docs_cfg["body_weight"]
    return (
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="UTF-8">\n'
        f"<title>Document {html.escape(doc_id)}</title>\n</head>\n<body>\n"
        f'<h1 data-pagefind-weight="{title_w}">Document {html.escape(doc_id)}</h1>\n'
        f'<p data-pagefind-weight="{body_w}">{html.escape(text)}</p>\n</body>\n</html>\n'
    )


def prepare(cfg, store, steps, log=print):
    """Write site/*.html with the document text transformed by `steps`. Returns counts."""
    ds = load(cfg)
    docs_cfg = cfg["docs"]
    transform = make_pipeline(steps)

    if store.site.exists():
        shutil.rmtree(store.site)
    store.site.mkdir(parents=True)

    keep = None
    if docs_cfg["sample"]:
        keep = ensure_sample(cfg, log)[0]

    n_docs = 0
    for doc in ds.docs_iter():
        if keep is not None and doc.doc_id not in keep:
            continue
        if docs_cfg["max_docs"] is not None and n_docs >= docs_cfg["max_docs"]:
            break
        page = render_doc(doc.doc_id, transform(doc.default_text()), docs_cfg)
        (store.site / f"{quote(doc.doc_id, safe='')}.html").write_text(page, encoding="utf-8")
        n_docs += 1
    (store.site / "index.html").write_text(LANDING_PAGE, encoding="utf-8")
    log(f"wrote {n_docs} documents")
    return {"documents": n_docs}
