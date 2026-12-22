#!/usr/bin/env python3
"""Generates website/src/data/forks.json from the real evaluation results in experiments/data.

Every commit of a corpus fork is one measured configuration (document representation x query
representation, pageLength 0.5) of the 96-run grid: nDCG@10, Recall@100, traffic, index size and
latency come from summary.csv. The commit also records which index (experiment + document
representation), query rewriting and ranking the demo must use to search the complete corpus live;
website/scripts/build-indexes.py builds exactly these indexes. What is invented: the fork/commit
structure, owners, and dates. The hub forks (template, Wikipedia sample) have no evaluation and
therefore no metrics.

Run (from the repository root, in Docker):
  docker run --rm --user $(id -u):$(id -g) -v "$PWD:/work" -w /work --entrypoint python3 forkbench \
      website/scripts/build-forks.py
"""
import csv
import hashlib
import json
import random
import sys
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from forkbench.config import load_config  # noqa: E402
from forkbench.transforms import STOPWORDS  # noqa: E402

OUT = ROOT / "website" / "src" / "data" / "forks.json"
MACHINE, REP = "gammaweb02", "rep-1"
PAGE_LENGTH = 0.5
N_QUERIES = 3
RANKING_KEYS = ("termFrequency", "pageLength", "termSimilarity", "termSaturation")

# corpus key -> experiment (which is also the dataset directory data/tira/<experiment>)
CORPORA = {
    "recipes": "recipes",
    "recipes-healthy": "recipes-healthy",
    "recipes-italian": "recipes-italian",
    "recipes-vegan": "recipes-vegan",
    "computer-science": "wikipedia-computer-science",
    "information-retrieval": "wikipedia-information-retrieval",
    "crime-movies": "wikipedia-crime-movies",
    "film-noir": "wikipedia-film-noir",
    "cities-germany": "wikipedia-cities-germany",
    "cities-thuringia": "wikipedia-cities-thuringia",
}

# The commits of every corpus fork: (key, message, kind, document representation, query representation, branch)
Q_RAW, Q_BEST = "strip", "strip-nostop-min3"
CHAIN = [
    ("sel", "{select}", "corpus", "raw", Q_RAW, "main"),
    ("qs", "Drop stopwords from queries", "ranking", "raw", Q_BEST, "main"),
    ("t200", "Index only the first 200 terms", "representation", "nostop-first200", Q_BEST, "main"),
    ("t50", "Lite: first 50 terms", "representation", "nostop-first50", Q_BEST, "lite"),
]

# Which commits (hence which indexes) a corpus gets, to keep the deployed demo small: the two most interesting corpora
# get all three document representations, three medium ones two, the rest only the raw index.
FULL = ["sel", "qs", "t200", "t50"]
MEDIUM = ["sel", "qs", "t200"]
BASIC = ["sel", "qs"]
DEPTH = {"computer-science": FULL, "recipes": FULL,
         "recipes-healthy": MEDIUM, "cities-germany": MEDIUM, "crime-movies": MEDIUM}

# Forks: `parent` is (parent fork, parent commit key); `select` is the message of the first commit.
FORKS = [
    dict(id="base", owner="forkable-search", name="template", title="Base", parent=None, corpus=None,
         about="The upstream template: a static engine, a ranking.yml with defaults, a CI workflow and a tests/ folder.",
         hub=[("init", "Initial commit: static search template", "ui"),
              ("rank", "Add ranking.yml with sensible defaults", "ranking"),
              ("ci", "Add test queries and the CI workflow", "ui")]),
    dict(id="recipes", owner="foodies", name="recipe-search", title="Recipes", parent=("base", "ci"), corpus="recipes",
         about="Food.com recipes with at least ten reviews: the parent of all recipe forks.",
         select="Import Food.com recipes with at least 10 reviews"),
    dict(id="healthy", owner="nutri-lab", name="healthy-recipes", title="Healthy recipes", parent=("recipes", "sel"),
         corpus="recipes-healthy", about="Only recipes tagged healthy.", select="Only recipes tagged healthy"),
    dict(id="italian", owner="nonna-collective", name="cucina", title="Italian recipes", parent=("recipes", "sel"),
         corpus="recipes-italian", about="Italian dishes only.", select="Only recipes tagged italian"),
    dict(id="vegan", owner="green-kitchen", name="vegan-recipes", title="Vegan recipes", parent=("recipes", "sel"),
         corpus="recipes-vegan", about="Only recipes tagged vegan.", select="Only recipes tagged vegan"),
    dict(id="wikipedia", owner="open-encyclopedia", name="wiki-search", title="Wikipedia", parent=("base", "ci"), corpus=None,
         about="A Wikipedia sample as the common parent of all topic forks.",
         hub=[("imp", "Import English Wikipedia articles", "corpus"),
              ("clean", "Strip infoboxes and navigation boxes", "corpus")]),
    dict(id="cs", owner="cs-reading-group", name="cs-wiki", title="Computer science", parent=("wikipedia", "clean"),
         corpus="computer-science", about="Articles on computer science.", select="Select articles in Category:Computer science"),
    dict(id="ir", owner="ir-lab", name="ir-wiki", title="Information retrieval", parent=("cs", "sel"),
         corpus="information-retrieval", about="Articles on search, ranking and evaluation.",
         select="Only articles related to information retrieval"),
    dict(id="crime", owner="cinephiles", name="crime-films", title="Crime movies", parent=("wikipedia", "clean"),
         corpus="crime-movies", about="Crime films from Wikipedia.", select="Select crime films"),
    dict(id="noir", owner="late-show", name="film-noir", title="Film noir", parent=("crime", "sel"),
         corpus="film-noir", about="Film noir and neo-noir.", select="Only films tagged film noir"),
    dict(id="germany", owner="de-places", name="staedte", title="Cities in Germany", parent=("wikipedia", "clean"),
         corpus="cities-germany", about="German towns and cities.", select="Select German settlements"),
    dict(id="thuringia", owner="thueringen-info", name="thueringen", title="Cities in Thuringia", parent=("germany", "sel"),
         corpus="cities-thuringia", about="Towns in Thuringia.", select="Only towns in Thuringia"),
]


class Evaluation:
    """The measured grid of one corpus."""

    def __init__(self, key):
        self.experiment = CORPORA[key]
        self.dir = ROOT / "experiments" / "data" / self.experiment / MACHINE / REP
        self.cfg = load_config(ROOT / "experiments" / f"{self.experiment}.yaml")
        self.rows = {}
        for r in csv.DictReader(open(self.dir / "summary.csv", encoding="utf-8")):
            if abs(float(r["ranking.pageLength"]) - PAGE_LENGTH) < 1e-9:
                self.rows[(r["doc_rep"], r["query_rep"])] = r
        self.docs = json.load(open(self.dir / "raw" / "index.json"))["documents"]
        self.queries = [json.loads(l) for l in open(ROOT / "data" / "tira" / self.experiment / "queries.jsonl", encoding="utf-8")][:N_QUERIES]

    def metrics(self, doc_rep, query_rep):
        r = self.rows[(doc_rep, query_rep)]
        return dict(docs=self.docs, ndcg10=round(float(r["ndcg_cut_10"]), 3), recall100=round(float(r["recall_100"]), 3),
                    indexMB=round(float(r["index_size_bytes"]) / 1e6, 1), transferMB=round(float(r["isolated.avg_kb"]) / 1000, 3),
                    latencyS=round(float(r["isolated.p50_ms"]) / 1000, 2))

    def search_setup(self, doc_rep, query_rep):
        """What the demo needs to reproduce the measured configuration live."""
        ranking = {k: self.cfg["ranking"][k][0] for k in RANKING_KEYS if k in self.cfg["ranking"]}
        ranking["pageLength"] = PAGE_LENGTH
        return dict(index=dict(experiment=self.experiment, docRep=doc_rep), queryRep=self.cfg["query"]["representations"][query_rep],
                    ranking=ranking)


def main():
    rnd = random.Random(2027)
    evals = {key: Evaluation(key) for key in CORPORA}
    forks, commits, index = [], [], {}
    clock = datetime(2026, 11, 20, 9, 0)
    for spec in FORKS:
        key = spec["corpus"]
        parent_commit = index[spec["parent"]] if spec["parent"] else None
        forks.append(dict(id=spec["id"], owner=spec["owner"], name=spec["name"], title=spec["title"], about=spec["about"],
                          parent=spec["parent"][0] if spec["parent"] else None, forkPoint=parent_commit, corpus=key,
                          url=f"https://{spec['owner']}.github.io/{spec['name']}/",
                          queries=[q["query"] for q in evals[key].queries] if key else []))
        if key:
            steps = [(k, m.format(select=spec["select"]), kind, dr, qr, br) for k, m, kind, dr, qr, br in CHAIN
                     if k in DEPTH.get(key, BASIC)]
        else:
            steps = [(k, m, kind, None, None, "main") for k, m, kind in spec["hub"]]
        last = {}
        for k, message, kind, doc_rep, query_rep, branch in steps:
            clock += timedelta(hours=rnd.randint(5, 40))
            base = last.get(branch) or last.get("main") or parent_commit
            cid = hashlib.sha1(f"{spec['id']}/{k}".encode()).hexdigest()[:7]
            commit = dict(id=cid, fork=spec["id"], branch=branch, parent=base, message=message, kind=kind,
                          author=spec["owner"], date=clock.strftime("%Y-%m-%dT%H:%M"), metrics=None)
            if key:
                ev = evals[key]
                commit["metrics"] = ev.metrics(doc_rep, query_rep)
                commit |= ev.search_setup(doc_rep, query_rep)
            commits.append(commit)
            index[(spec["id"], k)] = cid
            last[branch] = cid

    # Pareto flags (effectiveness vs traffic) among the measured commits of a corpus
    fork_corpus = {f["id"]: f["corpus"] for f in forks}
    groups = defaultdict(list)
    for c in commits:
        if c["metrics"]:
            groups[fork_corpus[c["fork"]]].append(c)
    for group in groups.values():
        for c in group:
            m = c["metrics"]
            c["pareto"] = not any(o["metrics"]["ndcg10"] >= m["ndcg10"] and o["metrics"]["transferMB"] <= m["transferMB"]
                                  and (o["metrics"]["ndcg10"] > m["ndcg10"] or o["metrics"]["transferMB"] < m["transferMB"]) for o in group)
    data = dict(
        note="Metrics are measured (experiments/data, gammaweb02) and every commit searches its real index; fork structure, owners and dates are illustrative. Generated by website/scripts/build-forks.py.",
        units=dict(ndcg10="nDCG@10", recall100="Recall@100", indexMB="index size [MB]", transferMB="traffic [MB/query]",
                   latencyS="latency [s]"),
        featured=["recipes", "healthy", "italian", "vegan", "cs", "ir", "crime", "noir", "germany", "thuringia"],
        stopwords=sorted(STOPWORDS), forks=forks, commits=commits)
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {OUT}: {len(forks)} forks, {len(commits)} commits, {OUT.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
