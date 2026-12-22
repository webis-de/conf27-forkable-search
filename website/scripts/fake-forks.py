#!/usr/bin/env python3
"""Generates website/src/data/forks.json: a plausible but FAKED fork graph for the demo.

Everything the UI shows comes from that file, so real commits and measurements can replace it later
without touching the UI. What is real: the corpora (data/subcorpora/*.jsonl, document counts, document
lengths) and the example-query results, which come from a small BM25 over the real documents.
What is faked: the fork/commit structure, authors, dates, and the effectiveness / cost numbers (a
smooth model calibrated on the scaling experiments).

Run (from the repository root, in Docker):
  docker run --rm --user $(id -u):$(id -g) -v "$PWD:/work" -w /work --entrypoint python3 forkbench \
      website/scripts/fake-forks.py
"""
import hashlib
import json
import math
import random
import re
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "website" / "src" / "data" / "forks.json"
STOP = set("a an and are as at be by for from has have in is it its of on or that the this to was were which with".split())
TOKEN = re.compile(r"[a-z0-9]+")

# corpus key -> (file, effectiveness ceiling nDCG@10 of the full text, queries)
CORPORA = {
    "recipes": ("recipes", 0.52, ["chicken soup", "chocolate cake", "quick weeknight dinner"]),
    "recipes-healthy": ("recipes-healthy", 0.51, ["low sugar dessert", "yogurt breakfast", "quick salad"]),
    "recipes-italian": ("recipes-italian", 0.55, ["lasagna", "tomato basil pasta", "tiramisu"]),
    "recipes-vegan": ("recipes-vegan", 0.49, ["chili", "chickpea curry", "cashew cream"]),
    "computer-science": ("computer-science", 0.46, ["sorting algorithm", "neural network", "database index"]),
    "information-retrieval": ("information-retrieval", 0.58, ["search engine ranking", "retrieval evaluation", "web crawler"]),
    "crime-movies": ("crime-movies", 0.41, ["bank heist", "detective investigation", "prison escape"]),
    "film-noir": ("film-noir", 0.44, ["femme fatale", "private detective", "1940s thriller"]),
    "cities-germany": ("cities-germany", 0.38, ["castle", "river town", "university city"]),
    "cities-thuringia": ("cities-thuringia", 0.52, ["Wartburg", "Erfurt", "porcelain"]),
}
# one-off sizes of corpora that are not a subcorpus file (imports before filtering)
EXTRA_DOCS = {"wikipedia": 40000, "food-dump": 231637}

# Forks. Each commit: (key, message, kind, changes, branch); `from` is (parent fork, parent commit key).
# changes: docs (new document count), trunc (keep the first N terms; 0 = all), nostop, tb (title boost),
# corpus (which corpus the numbers/results belong to), values (a "values" boost: label, regex, weight).
FORKS = [
    dict(id="base", owner="forkable-search", name="template", title="Base", parent=None, corpus=None,
         about="The upstream template: a static engine, a ranking.yml with defaults, a CI workflow and a tests/ folder.",
         commits=[
             ("init", "Initial commit: static search template", "ui", {}, "main"),
             ("rank", "Add ranking.yml with sensible defaults", "ranking", {"tb": 1.0}, "main"),
             ("ci", "Add test queries and the CI workflow", "ui", {}, "main"),
         ]),
    dict(id="recipes", owner="foodies", name="recipe-search", title="Recipes", parent=("base", "ci"), corpus="recipes",
         about="Food.com recipes with at least ten reviews: the parent of all recipe forks.",
         commits=[
             ("dump", "Import the Food.com dump (231k recipes)", "corpus", {"docs": 231637, "trunc": 0}, "main"),
             ("rev", "Keep only recipes with at least 10 reviews", "corpus", {"docs": None}, "main"),
             ("t100", "Index only the first 100 terms", "representation", {"trunc": 100}, "main"),
             ("tb2", "Boost recipe titles x2", "ranking", {"tb": 2.0}, "main"),
             ("t25", "Lite: first 25 terms, stopwords removed", "representation", {"trunc": 25, "nostop": True}, "lite"),
         ]),
    dict(id="healthy", owner="nutri-lab", name="healthy-recipes", title="Healthy recipes", parent=("recipes", "rev"),
         corpus="recipes-healthy", about="Only recipes tagged healthy.",
         commits=[
             ("tag", "Only recipes tagged healthy", "corpus", {"docs": None}, "main"),
             ("low", "Prefer low-calorie recipes", "ranking", {"values": ("low-calorie", r"low-calorie|low-fat|low-sodium", 0.12)}, "main"),
             ("t100", "Use only the first 100 terms", "representation", {"trunc": 100}, "main"),
             ("t50", "Use only 50 terms, remove stopwords", "representation", {"trunc": 50, "nostop": True}, "main"),
         ]),
    dict(id="healthy-quick", owner="busy-parents", name="healthy-in-30", title="Healthy in 30 minutes", parent=("healthy", "low"),
         corpus="recipes-healthy", about="A community fork for weeknights: only recipes ready in 30 minutes.",
         commits=[
             ("q", "Only recipes ready in 30 minutes", "corpus", {"docs": 2945}, "main"),
             ("pt", "Boost 15-minutes-or-less", "ranking", {"values": ("quick", r"15-minutes-or-less|30-minutes-or-less", 0.2)}, "main"),
             ("t50", "First 50 terms", "representation", {"trunc": 50}, "main"),
         ]),
    dict(id="italian", owner="nonna-collective", name="cucina", title="Italian recipes", parent=("recipes", "rev"),
         corpus="recipes-italian", about="Italian dishes only.",
         commits=[
             ("it", "Only recipes tagged italian", "corpus", {"docs": None}, "main"),
             ("t100", "First 100 terms", "representation", {"trunc": 100}, "main"),
             ("tb3", "Titles carry the dish name: boost x3", "ranking", {"tb": 3.0}, "main"),
         ]),
    dict(id="vegan", owner="green-kitchen", name="vegan-recipes", title="Vegan recipes", parent=("recipes", "rev"),
         corpus="recipes-vegan", about="Only recipes tagged vegan.",
         commits=[
             ("vg", "Only recipes tagged vegan", "corpus", {"docs": None}, "main"),
             ("ing", "Prefer recipes with plant-based protein", "ranking", {"values": ("plant protein", r"tofu|tempeh|lentil|chickpea|beans", 0.12)}, "main"),
             ("t50", "First 50 terms", "representation", {"trunc": 50}, "main"),
         ]),
    dict(id="wikipedia", owner="open-encyclopedia", name="wiki-search", title="Wikipedia", parent=("base", "ci"), corpus=None,
         about="A Wikipedia sample as the common parent of all topic forks.",
         commits=[
             ("imp", "Import 40,000 English Wikipedia articles", "corpus", {"docs": 40000, "trunc": 0}, "main"),
             ("clean", "Strip infoboxes and navigation boxes", "corpus", {}, "main"),
             ("t200", "First 200 terms", "representation", {"trunc": 200}, "main"),
         ]),
    dict(id="cs", owner="cs-reading-group", name="cs-wiki", title="Computer science", parent=("wikipedia", "clean"),
         corpus="computer-science", about="Articles on computer science.",
         commits=[
             ("sel", "Select articles in Category:Computer science", "corpus", {"docs": None}, "main"),
             ("t200", "First 200 terms", "representation", {"trunc": 200}, "main"),
             ("t100", "First 100 terms, stopwords removed", "representation", {"trunc": 100, "nostop": True}, "main"),
             ("tb2", "Boost titles x2", "ranking", {"tb": 2.0}, "main"),
         ]),
    dict(id="ir", owner="ir-lab", name="ir-wiki", title="Information retrieval", parent=("cs", "sel"),
         corpus="information-retrieval", about="Articles on search, ranking and evaluation.",
         commits=[
             ("sel", "Only articles related to information retrieval", "corpus", {"docs": None}, "main"),
             ("sw", "Remove stopwords", "representation", {"nostop": True}, "main"),
             ("tb2", "Boost titles x2", "ranking", {"tb": 2.0}, "main"),
             ("t100", "First 100 terms", "representation", {"trunc": 100}, "lite"),
         ]),
    dict(id="crime", owner="cinephiles", name="crime-films", title="Crime movies", parent=("wikipedia", "clean"),
         corpus="crime-movies", about="Crime films from Wikipedia.",
         commits=[
             ("sel", "Select crime films", "corpus", {"docs": None}, "main"),
             ("t100", "First 100 terms", "representation", {"trunc": 100}, "main"),
             ("tb2", "Boost titles x2", "ranking", {"tb": 2.0}, "main"),
         ]),
    dict(id="noir", owner="late-show", name="film-noir", title="Film noir", parent=("crime", "sel"),
         corpus="film-noir", about="Film noir and neo-noir.",
         commits=[
             ("sel", "Only films tagged film noir", "corpus", {"docs": None}, "main"),
             ("old", "Prefer films before 1960", "ranking", {"values": ("classic era", r"19[2-5][0-9]", 0.18)}, "main"),
             ("t50", "First 50 terms", "representation", {"trunc": 50}, "main"),
         ]),
    dict(id="germany", owner="de-places", name="staedte", title="Cities in Germany", parent=("wikipedia", "clean"),
         corpus="cities-germany", about="German towns and cities.",
         commits=[
             ("sel", "Select German settlements", "corpus", {"docs": None}, "main"),
             ("t100", "First 100 terms", "representation", {"trunc": 100}, "main"),
             ("t50", "First 50 terms, stopwords removed", "representation", {"trunc": 50, "nostop": True}, "main"),
         ]),
    dict(id="thuringia", owner="thueringen-info", name="thueringen", title="Cities in Thuringia", parent=("germany", "sel"),
         corpus="cities-thuringia", about="Towns in Thuringia.",
         commits=[
             ("sel", "Only towns in Thuringia", "corpus", {"docs": None}, "main"),
             ("loc", "Prefer tourist destinations", "ranking", {"values": ("tourism", r"castle|museum|unesco|festival", 0.15)}, "main"),
             ("full", "Full text (the corpus is tiny)", "representation", {"trunc": 0}, "main"),
         ]),
]


def tokens(text):
    return TOKEN.findall(text.lower())


class Corpus:
    """Real documents plus positional postings (first CAP terms) for BM25 under different truncations."""
    CAP = 300

    def __init__(self, key):
        self.docs = [json.loads(line) for line in open(ROOT / "data" / "subcorpora" / f"{CORPORA[key][0]}.jsonl", encoding="utf-8")]
        lengths = [len(d["text"].split()) for d in self.docs]
        self.avg_len = sum(lengths) / len(lengths)
        self.title_terms = [tokens(d["title"]) for d in self.docs]
        self.post = defaultdict(lambda: defaultdict(list))
        for i, d in enumerate(self.docs):
            for pos, tok in enumerate(tokens(d["text"])[: self.CAP]):
                self.post[tok][i].append(pos)
        self.by_id = {d["id"]: i for i, d in enumerate(self.docs)}
        self.cache = {}

    def search(self, query, trunc, nostop, tb, values, k=5):
        key = (query, trunc, nostop, tb, values)
        if key in self.cache:
            return self.cache[key]
        cap = trunc or self.CAP
        terms = [t for t in tokens(query) if not (nostop and t in STOP)]
        n = len(self.docs)
        scores = defaultdict(float)
        for t in set(terms):
            body = {i: sum(1 for p in pos if p < cap) for i, pos in self.post.get(t, {}).items()}
            body = {i: c for i, c in body.items() if c}
            titled = [i for i, tt in enumerate(self.title_terms) if t in tt]
            hit = set(body) | set(titled)
            if not hit:
                continue
            idf = math.log(1 + n / len(hit))
            for i in hit:
                tf = body.get(i, 0) + (tb if i in titled else 0) * 2
                scores[i] += idf * tf * 2.2 / (tf + 1.2 * (0.25 + 0.75 * min(cap, 400) / 200))
        if values:
            rx = re.compile(values[1])
            for i in scores:
                text = " ".join(tokens(self.docs[i]["text"])[:self.CAP]) + " " + self.docs[i]["text"][-300:].lower()
                if rx.search(text):
                    scores[i] *= 1 + values[2]
        top = sorted(scores, key=lambda i: (-scores[i], i))[:k]
        self.cache[key] = top
        return top


def metrics(corpus_key, docs, trunc, nostop, tb, values, avg_len, rnd):
    """A smooth model calibrated on the scaling experiments (see analysis/scaling.py)."""
    length = min(avg_len, trunc) if trunc else avg_len
    toks = docs * length * (0.68 if nostop else 1.0)
    ceiling = CORPORA[corpus_key][1]
    coverage = 1 - 0.45 * math.exp(-trunc / min(70 + 0.02 * avg_len, 150)) if trunc else 1.0
    ndcg = ceiling * coverage + (0.015 if nostop else 0) + 0.02 * math.log2(tb) + (0.01 if values else 0) + rnd.gauss(0, 0.004)
    ndcg = max(0.01, min(0.9, ndcg))
    recall = min(0.97, ndcg * 1.35 + 0.22 + rnd.gauss(0, 0.006))
    index_mb = toks * 9.5e-6 + 0.4
    transfer = 0.04 + 0.07 * (toks / 1e6) ** 1.3
    return dict(docs=docs, ndcg10=round(ndcg, 3), recall100=round(recall, 3), indexMB=round(index_mb, 1),
                transferMB=round(transfer, 3), coldStartMB=round(0.08 + 0.02 * index_mb, 2),
                latencyS=round(0.12 + 0.35 * transfer, 2))


def main():
    rnd = random.Random(2027)
    corpora = {key: Corpus(key) for key in CORPORA}
    forks, commits = [], []
    index = {}  # (fork, key) -> commit id
    clock = datetime(2026, 11, 20, 9, 0)
    doc_table, states = {}, {}
    for spec in FORKS:
        corpus_key = spec["corpus"]
        state = dict(docs=0, trunc=0, nostop=False, tb=1.0, values=None)
        last_per_branch, parent_commit = {}, None
        if spec["parent"]:
            parent_commit = index[spec["parent"]]
            state.update(states[parent_commit])
        forks.append(dict(id=spec["id"], owner=spec["owner"], name=spec["name"], title=spec["title"], about=spec["about"],
                          parent=spec["parent"][0] if spec["parent"] else None, forkPoint=parent_commit, corpus=corpus_key,
                          url=f"https://{spec['owner']}.github.io/{spec['name']}/"))
        for key, message, kind, change, branch in spec["commits"]:
            clock += timedelta(hours=rnd.randint(5, 40))
            base = last_per_branch.get(branch) or last_per_branch.get("main") or parent_commit
            cstate = dict(states[base]) if base in states else dict(state)
            for k, v in change.items():
                if k == "docs":
                    cstate["docs"] = v if v is not None else (len(corpora[corpus_key].docs) if corpus_key else cstate["docs"])
                else:
                    cstate[k] = v
            cid = hashlib.sha1(f"{spec['id']}/{key}".encode()).hexdigest()[:7]
            commit = dict(id=cid, fork=spec["id"], branch=branch, parent=base, message=message, kind=kind,
                          author=spec["owner"], date=clock.strftime("%Y-%m-%dT%H:%M"))
            if corpus_key:
                c = corpora[corpus_key]
                docs = cstate["docs"] or len(c.docs)
                m = metrics(corpus_key, docs, cstate["trunc"], cstate["nostop"], cstate["tb"], cstate["values"], c.avg_len, rnd)
                # a corpus import that has not been filtered yet is far bigger than the final corpus
                if docs > len(c.docs):
                    m["ndcg10"] = round(m["ndcg10"] * 0.9, 3)
                commit["metrics"] = m
                values = tuple(cstate["values"]) if cstate["values"] else None
                commit["results"] = {q: c.search(q, cstate["trunc"], cstate["nostop"], cstate["tb"], values) for q in CORPORA[corpus_key][2]}
                commit["results"] = {q: [f"{corpus_key}:{c.docs[i]['id']}" for i in ids] for q, ids in commit["results"].items()}
                for q_ids in commit["results"].values():
                    for did in q_ids:
                        if did not in doc_table:
                            d = c.docs[c.by_id[did.split(":", 1)[1]]]
                            doc_table[did] = dict(title=d["title"], url=d["url"], snippet=re.sub(r"\s+", " ", d["text"])[:150].strip())
            else:
                commit["metrics"] = None
            commits.append(commit)
            states[cid] = cstate
            index[(spec["id"], key)] = cid
            last_per_branch[branch] = cid

    # Pareto flags (effectiveness vs transfer) among the commits of a corpus with the final document count
    by_corpus = defaultdict(list)
    for c in commits:
        if c["metrics"] and c["metrics"]["docs"] == len(corpora[next(f for f in forks if f["id"] == c["fork"])["corpus"]].docs):
            by_corpus[next(f for f in forks if f["id"] == c["fork"])["corpus"]].append(c)
    for group in by_corpus.values():
        for c in group:
            c["pareto"] = not any(o is not c and o["metrics"]["ndcg10"] >= c["metrics"]["ndcg10"] and o["metrics"]["transferMB"] <= c["metrics"]["transferMB"]
                                  and (o["metrics"]["ndcg10"] > c["metrics"]["ndcg10"] or o["metrics"]["transferMB"] < c["metrics"]["transferMB"]) for o in group)
    for f in forks:
        f["queries"] = CORPORA[f["corpus"]][2] if f["corpus"] else []
    doc_table_used = {k: v for k, v in doc_table.items()}
    data = dict(
        note="FAKED fork graph for the demo (structure and numbers); documents and example results are real. Generated by website/scripts/fake-forks.py.",
        units=dict(ndcg10="nDCG@10", recall100="Recall@100", indexMB="index size [MB]", transferMB="traffic [MB/query]",
                   coldStartMB="cold start [MB]", latencyS="latency [s]"),
        featured=["recipes", "healthy", "italian", "vegan", "cs", "ir", "crime", "noir", "germany", "thuringia"],
        forks=forks, commits=commits, docs=doc_table_used)
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT}: {len(forks)} forks, {len(commits)} commits, {len(doc_table_used)} documents, {OUT.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
