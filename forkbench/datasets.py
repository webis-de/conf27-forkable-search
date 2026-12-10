"""Turn an ir_datasets collection into a static HTML site; queries and qrels are read from the collection on demand."""

import html
import shutil
from collections import defaultdict
from urllib.parse import quote, unquote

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


def load(cfg):
    """The ir_datasets collection of an experiment (lsr-benchmark datasets must have been downloaded on the host)."""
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
    """Inverse of the file naming used in `prepare`."""
    name = url.split("?")[0].rstrip("/").split("/")[-1]
    if name.endswith(".html"):
        name = name[: -len(".html")]
    return unquote(name)


def load_qrels(cfg):
    qrels = defaultdict(dict)
    for qrel in load(cfg).qrels_iter():
        qrels[str(qrel.query_id)][qrel.doc_id] = int(qrel.relevance)
    return dict(qrels)


def load_queries(cfg):
    """(qid, text) of all queries that have judgements."""
    judged = set(load_qrels(cfg))
    return [(str(q.query_id), query_text(q)) for q in load(cfg).queries_iter() if str(q.query_id) in judged]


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

    n_docs = 0
    for doc in ds.docs_iter():
        if docs_cfg["max_docs"] is not None and n_docs >= docs_cfg["max_docs"]:
            break
        page = render_doc(doc.doc_id, transform(doc.default_text()), docs_cfg)
        (store.site / f"{quote(doc.doc_id, safe='')}.html").write_text(page, encoding="utf-8")
        n_docs += 1
    (store.site / "index.html").write_text(LANDING_PAGE, encoding="utf-8")
    log(f"wrote {n_docs} documents")
    return {"documents": n_docs}
