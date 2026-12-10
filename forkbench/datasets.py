"""Turn an ir_datasets collection into a static HTML site plus qrels/queries."""

import html
import shutil
from urllib.parse import quote, unquote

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


def load_queries(dataset_id):
    import ir_datasets

    ds = ir_datasets.load(dataset_id)
    return [(str(q.query_id), query_text(q)) for q in ds.queries_iter()]


def doc_id_from_url(url):
    """Inverse of the file naming used in `prepare`."""
    name = url.split("?")[0].rstrip("/").split("/")[-1]
    if name.endswith(".html"):
        name = name[: -len(".html")]
    return unquote(name)


def read_queries(path):
    with open(path, encoding="utf-8") as f:
        return [tuple(line.rstrip("\n").split("\t", 1)) for line in f if line.strip()]


def render_doc(doc_id, text, docs_cfg):
    title_w, body_w = docs_cfg["title_weight"], docs_cfg["body_weight"]
    return (
        '<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="UTF-8">\n'
        f"<title>Document {html.escape(doc_id)}</title>\n</head>\n<body>\n"
        f'<h1 data-pagefind-weight="{title_w}">Document {html.escape(doc_id)}</h1>\n'
        f'<p data-pagefind-weight="{body_w}">{html.escape(text)}</p>\n</body>\n</html>\n'
    )


def _preprocessor(docs_cfg):
    if docs_cfg["preprocess"] != "spacy":
        return lambda text: text
    import spacy

    nlp = spacy.load("en_core_web_sm")
    max_words = docs_cfg["max_words"]

    def run(text):
        tokens = [t.text for t in nlp(text) if t.is_alpha]
        return " ".join(tokens[:max_words])

    return run


def prepare(cfg, store, log=print):
    """Write site/*.html, data/qrels.txt and data/queries.tsv. Returns counts."""
    import ir_datasets

    if cfg["dataset"].startswith("lsr-benchmark/"):
        from lsr_benchmark import register_to_ir_datasets

        register_to_ir_datasets(cfg["dataset"].split("/", 1)[1])  # downloads from TIRA
    ds = ir_datasets.load(cfg["dataset"])
    docs_cfg = cfg["docs"]
    prep = _preprocessor(docs_cfg)

    if store.site.exists():
        shutil.rmtree(store.site)
    store.site.mkdir(parents=True)
    store.ensure()

    ids = set()
    for doc in ds.docs_iter():
        if docs_cfg["max_docs"] is not None and len(ids) >= docs_cfg["max_docs"]:
            break
        page = render_doc(doc.doc_id, prep(doc.default_text()), docs_cfg)
        (store.site / f"{quote(doc.doc_id, safe='')}.html").write_text(page, encoding="utf-8")
        ids.add(doc.doc_id)
    (store.site / "index.html").write_text(LANDING_PAGE, encoding="utf-8")
    log(f"wrote {len(ids)} documents")

    judged = set()
    n_qrels = 0
    with open(store.qrels_path, "w", encoding="utf-8") as f:
        for qrel in ds.qrels_iter():
            if qrel.doc_id in ids:
                f.write(f"{qrel.query_id} 0 {qrel.doc_id} {qrel.relevance}\n")
                judged.add(str(qrel.query_id))
                n_qrels += 1

    queries = [(qid, text) for qid, text in load_queries(cfg["dataset"]) if qid in judged]
    with open(store.queries_path, "w", encoding="utf-8") as f:
        for qid, text in queries:
            f.write(f"{qid}\t{text}\n")
    log(f"wrote {n_qrels} qrels, {len(queries)} judged queries")
    return {"documents": len(ids), "qrels": n_qrels, "queries": len(queries)}

