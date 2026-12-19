"""Extract the high-quality recipes subcorpus from the Food.com dataset (Majumder et al., EMNLP 2019).

Writes four subcorpora next to --output (default data/subcorpora/): recipes (all), recipes-italian,
recipes-healthy, recipes-vegan, selected by Food.com tags.

Each subcorpus has its own review and rating thresholds (see SUBSETS); the topical ones are relaxed
to make them larger. All require a description and at least MIN_STEPS steps. Output matches the Wikipedia subcorpora
(id, url, title, text) so tira_dataset.py can process it unchanged.

Usage: python scripts/extract_recipes.py [--input data/recipes] [--output data/subcorpora]
"""
import argparse
import ast
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

from tqdm import tqdm

MIN_STEPS = 3

# name -> (tag rule, minimum reviews, minimum average rating)
SUBSETS = {
    "recipes": (lambda tags: True, 10, 4.5),
    "recipes-italian": (lambda tags: "italian" in tags, 3, 4.0),
    "recipes-healthy": (lambda tags: "healthy" in tags, 5, 4.0),
    "recipes-vegan": (lambda tags: "vegan" in tags, 3, 4.0),
}

csv.field_size_limit(10**9)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="data/recipes")
    parser.add_argument("--output", default="data/subcorpora")
    args = parser.parse_args()
    src = Path(args.input)

    count, total = Counter(), defaultdict(float)
    with open(src / "RAW_interactions.csv", newline="") as f:
        for row in tqdm(csv.DictReader(f), desc="interactions", unit="rows"):
            count[row["recipe_id"]] += 1
            total[row["recipe_id"]] += float(row["rating"])

    kept = Counter()
    Path(args.output).mkdir(parents=True, exist_ok=True)
    outs = {name: open(Path(args.output) / f"{name}.jsonl", "w") for name in SUBSETS}
    with open(src / "RAW_recipes.csv", newline="") as f:
        for row in tqdm(csv.DictReader(f), desc="recipes", unit="rows"):
            rid = row["id"]
            n = count[rid]
            if n == 0 or not row["description"].strip() or int(row["n_steps"]) < MIN_STEPS:
                continue
            ingredients = ast.literal_eval(row["ingredients"])
            steps = ast.literal_eval(row["steps"])
            tags = ast.literal_eval(row["tags"])
            text = "\n".join([
                row["description"].strip(),
                "Ingredients: " + ", ".join(ingredients),
                "Steps: " + " ".join(f"{i}. {s}" for i, s in enumerate(steps, 1)),
                f"Time: {row['minutes']} minutes",
                "Tags: " + ", ".join(tags),
            ])
            record = {"id": rid, "url": f"https://www.food.com/recipe/{rid}", "title": row["name"], "text": text}
            for name, (rule, min_reviews, min_rating) in SUBSETS.items():
                if n >= min_reviews and total[rid] / n >= min_rating and rule(tags):
                    outs[name].write(json.dumps(record, ensure_ascii=False) + "\n")
                    kept[name] += 1
    for out in outs.values():
        out.close()
    print(dict(kept))


if __name__ == "__main__":
    main()
