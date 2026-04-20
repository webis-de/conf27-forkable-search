import os
import glob
import json
import pytrec_eval

OUTPUT_DIR = "/output"
DATASET = os.getenv("DATASET", "unknown")

def load_qrels(path="qrels.txt"):
    qrels = {}
    with open(path) as f:
        for line in f:
            qid, _, docid, rel = line.split()
            if qid not in qrels:
                qrels[qid] = {}
            qrels[qid][docid] = int(rel)
    return qrels

def load_run(path):
    run = {}
    with open(path) as f:
        for line in f:
            qid, _, docid, _, score, _ = line.split()
            if qid not in run:
                run[qid] = {}
            run[qid][docid] = float(score)
    return run

def evaluate_run(qrels, run):
    evaluator = pytrec_eval.RelevanceEvaluator(qrels, {"map", "ndcg"})
    results = evaluator.evaluate(run)

    map_scores = []
    ndcg_scores = []

    for qid in results:
        map_scores.append(results[qid]["map"])
        ndcg_scores.append(results[qid]["ndcg"])

    if not map_scores:
        return 0.0, 0.0

    return (
        sum(map_scores) / len(map_scores),
        sum(ndcg_scores) / len(ndcg_scores)
    )

def update_metrics_file(dataset_path, config_name, map_score, ndcg_score):
    metrics_path = os.path.join(dataset_path, f"metrics_{config_name}.json")

    if not os.path.exists(metrics_path):
        print(f"Warning: metrics file not found: {metrics_path}")
        return

    try:
        with open(metrics_path, "r") as f:
            metrics_data = json.load(f)
    except json.JSONDecodeError:
        print(f"Warning: invalid JSON in {metrics_path}, skipping")
        return

    metrics_data["effectiveness"] = {
    "map": map_score,
    "ndcg": ndcg_score
}

    with open(metrics_path, "w") as f:
        json.dump(metrics_data, f, indent=2)

    print(f"Updated metrics file: {metrics_path}")

def main():
    qrels = load_qrels()

    dataset_path = os.path.join(OUTPUT_DIR, DATASET)
    run_files = glob.glob(os.path.join(dataset_path, "run_*.txt"))

    print(f"Found {len(run_files)} run files")

    results_summary = []

    for run_file in run_files:
        run = load_run(run_file)
        map_score, ndcg_score = evaluate_run(qrels, run)

        config_name = os.path.basename(run_file).replace("run_", "").replace(".txt", "")

        print(config_name)
        print(f"MAP: {map_score:.4f}")
        print(f"nDCG: {ndcg_score:.4f}")

        results_summary.append({
            "config": config_name,
            "map": map_score,
            "ndcg": ndcg_score
        })

        update_metrics_file(dataset_path, config_name, map_score, ndcg_score)

    output_file = os.path.join(dataset_path, "results.json")
    with open(output_file, "w") as f:
        json.dump(results_summary, f, indent=2)


if __name__ == "__main__":
    main()