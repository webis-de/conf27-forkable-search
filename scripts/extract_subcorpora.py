#!/usr/bin/env python3
"""Extracts topical subcorpora from the Wikipedia parquet files by keyword rules.

Usage: python scripts/extract_subcorpora.py [wikipedia-dir] [out-dir]
Defaults: data/wikipedia-en/20231101.en  ->  data/subcorpora/<name>.jsonl

Edit RULES to change a subcorpus. A rule is a function (title, text) -> bool.
"""
import json
import re
import sys
from pathlib import Path

import pyarrow.parquet as pq
from tqdm import tqdm


def count(text, keywords):
    text = text.lower()
    return sum(k in text for k in keywords)


def is_place(text, country):
    # Wikipedia place articles open like "X is a town in Thuringia, Germany."
    return bool(re.search(r"\bis an? [\w\- ]{0,40}\b(city|town|municipality)\b", text[:300])) and country in text[:300]


IR = ["information retrieval", "search engine", "inverted index", "tf-idf", "bm25", "web crawler", "query expansion", "relevance feedback"]
CS = ["computer science", "algorithm", "programming language", "data structure", "software", "computational complexity", "operating system"]

RULES = {
    "film-noir": lambda t, x: "film noir" in x[:1500].lower(),
    "crime-movies": lambda t, x: count(x[:1500], ["crime film", "crime movie", "gangster film", "heist film", "detective film"]) >= 1,
    "information-retrieval": lambda t, x: count(x, IR) >= 2,
    "computer-science": lambda t, x: count(x[:1500], CS) >= 2,
    "cities-thuringia": lambda t, x: is_place(x, "Thuringia"),
    "cities-germany": lambda t, x: is_place(x, "Germany"),
}


def main():
    src = Path(sys.argv[1] if len(sys.argv) > 1 else "data/wikipedia-en/20231101.en")
    out = Path(sys.argv[2] if len(sys.argv) > 2 else "data/subcorpora")
    out.mkdir(parents=True, exist_ok=True)
    files = sorted(src.glob("*.parquet"))
    handles = {name: open(out / f"{name}.jsonl", "w") for name in RULES}
    counts = dict.fromkeys(RULES, 0)
    try:
        for f in tqdm(files, desc="files"):
            pf = pq.ParquetFile(f)
            with tqdm(total=pf.metadata.num_rows, desc=f.name, leave=False) as bar:
                for batch in pf.iter_batches(batch_size=2000):
                    for row in batch.to_pylist():
                        for name, rule in RULES.items():
                            if rule(row["title"], row["text"]):
                                handles[name].write(json.dumps(row, ensure_ascii=False) + "\n")
                                counts[name] += 1
                    bar.update(batch.num_rows)
    finally:
        for h in handles.values():
            h.close()
    print(counts)


if __name__ == "__main__":
    main()
