import glob
import json
import os

BASE_DIR = r"C:/Users/Anwender/ir_runs/cranfield"

MAP_THRESHOLD_RATIO = 0.0
NDCG_THRESHOLD_RATIO = 0.0
TOP_K = 5

def load_metrics_files(base_dir):
    metrics_files = sorted(glob.glob(os.path.join(base_dir, "metrics_*.json")))
    rows = []

    for path in metrics_files:
        try:
            with open(path, "r", encoding="utf-8") as f:
                m = json.load(f)
        except Exception as e:
            print(f"Skipping invalid file {path}: {e}")
            continue

        try:
            row = {
                "config_name": m["config_name"],
                "map": m["effectiveness"]["map"],
                "ndcg": m["effectiveness"]["ndcg"],

                "cached_latency_ms": m["cached_benchmark"]["queries"]["total_query"]["avg_latency_ms"],
                "cached_bytes": m["cached_benchmark"]["queries"]["total_query"]["avg_bytes"],
                "cached_throughput_qps": m["cached_benchmark"]["throughput_qps"],

                "isolated_latency_ms": m["isolated"]["queries"]["total_query"]["avg_latency_ms"],
                "isolated_bytes": m["isolated"]["queries"]["total_query"]["avg_bytes"],
                "isolated_throughput_qps": m["isolated"]["throughput_qps"],

                "path": path,
            }
            rows.append(row)
        except KeyError as e:
            print(f"Skipping incomplete file {path}: missing key {e}")
            continue

    return rows

def filter_by_effectiveness(rows, map_ratio=0.98, ndcg_ratio=0.98):
    if not rows:
        return [], 0.0, 0.0, 0.0, 0.0

    best_map = max(r["map"] for r in rows)
    best_ndcg = max(r["ndcg"] for r in rows)

    min_map = best_map * map_ratio
    min_ndcg = best_ndcg * ndcg_ratio

    filtered = [
        r for r in rows
        if r["map"] >= min_map and r["ndcg"] >= min_ndcg
    ]

    return filtered, best_map, best_ndcg, min_map, min_ndcg

def rank_by_cached_efficiency(rows):
    return sorted(
        rows,
        key=lambda r: (
            r["cached_latency_ms"],
            r["cached_bytes"],
            -r["cached_throughput_qps"],
        )
    )

def rank_by_isolated_efficiency(rows):
    return sorted(
        rows,
        key=lambda r: (
            r["isolated_latency_ms"],
            r["isolated_bytes"],
            -r["isolated_throughput_qps"],
        )
    )

def find_best_map_config(rows):
    return max(
        rows,
        key=lambda r: (
            r["map"],
            r["ndcg"],
            -r["cached_latency_ms"],
            -r["cached_throughput_qps"],
        )
    )

def find_best_ndcg_config(rows):
    return max(
        rows,
        key=lambda r: (
            r["ndcg"],
            r["map"],
            -r["cached_latency_ms"],
            -r["cached_throughput_qps"],
        )
    )

def print_config_summary(title, r):
    print(f"{title}")
    print(f"   {r['config_name']}")
    print(f"   MAP:                    {r['map']:.6f}")
    print(f"   nDCG:                   {r['ndcg']:.6f}")
    print(f"   cached latency ms:      {r['cached_latency_ms']:.6f}")
    print(f"   cached avg bytes:       {r['cached_bytes']:.6f}")
    print(f"   cached throughput qps:  {r['cached_throughput_qps']:.6f}")
    print(f"   isolated latency ms:    {r['isolated_latency_ms']:.6f}")
    print(f"   isolated avg bytes:     {r['isolated_bytes']:.6f}")
    print(f"   isolated throughput:    {r['isolated_throughput_qps']:.6f}")
    print()

def print_cached_top(rows, top_k):
    print(f"Top {len(rows[:top_k])} most efficient configs after effectiveness filtering (cached):\n")

    for idx, r in enumerate(rows[:top_k], start=1):
        print(f"{idx}. {r['config_name']}")
        print(f"   MAP:                    {r['map']:.6f}")
        print(f"   nDCG:                   {r['ndcg']:.6f}")
        print(f"   cached latency ms:      {r['cached_latency_ms']:.6f}")
        print(f"   cached avg bytes:       {r['cached_bytes']:.6f}")
        print(f"   cached throughput qps:  {r['cached_throughput_qps']:.6f}")
        print()

def print_isolated_top(rows, top_k):
    print(f"Top {len(rows[:top_k])} most efficient configs after effectiveness filtering (isolated):\n")

    for idx, r in enumerate(rows[:top_k], start=1):
        print(f"{idx}. {r['config_name']}")
        print(f"   MAP:                      {r['map']:.6f}")
        print(f"   nDCG:                     {r['ndcg']:.6f}")
        print(f"   isolated latency ms:      {r['isolated_latency_ms']:.6f}")
        print(f"   isolated avg bytes:       {r['isolated_bytes']:.6f}")
        print(f"   isolated throughput qps:  {r['isolated_throughput_qps']:.6f}")
        print()

def main():
    rows = load_metrics_files(BASE_DIR)

    if not rows:
        print(f"No usable metrics files found in: {BASE_DIR}")
        return

    filtered, best_map, best_ndcg, min_map, min_ndcg = filter_by_effectiveness(
        rows,
        map_ratio=MAP_THRESHOLD_RATIO,
        ndcg_ratio=NDCG_THRESHOLD_RATIO,
    )

    best_map_config = find_best_map_config(rows)
    best_ndcg_config = find_best_ndcg_config(rows)

    fastest_cached_overall = rank_by_cached_efficiency(rows)[0]
    fastest_isolated_overall = rank_by_isolated_efficiency(rows)[0]

    print(f"Found {len(rows)} usable metrics files")
    print(f"Best MAP:  {best_map:.6f}")
    print(f"Best nDCG: {best_ndcg:.6f}")
    print()

    if best_map_config["config_name"] == best_ndcg_config["config_name"]:
        print_config_summary("Most effective config (best MAP and best nDCG):", best_map_config)
    else:
        print_config_summary("Most effective config by MAP:", best_map_config)
        print_config_summary("Most effective config by nDCG:", best_ndcg_config)

    print_config_summary("Most efficient config overall (cached, no effectiveness filter):", fastest_cached_overall)
    print_config_summary("Most efficient config overall (isolated, no effectiveness filter):", fastest_isolated_overall)

    print(f"Filtering for MAP  >= {MAP_THRESHOLD_RATIO:.2f} * best_MAP  = {min_map:.6f}")
    print(f"Filtering for nDCG >= {NDCG_THRESHOLD_RATIO:.2f} * best_nDCG = {min_ndcg:.6f}")
    print(f"Configs passing effectiveness filter: {len(filtered)}")
    print()

    if not filtered:
        print("No configs passed the effectiveness filter.")
        return

    cached_ranked = rank_by_cached_efficiency(filtered)
    isolated_ranked = rank_by_isolated_efficiency(filtered)

    print_cached_top(cached_ranked, TOP_K)
    print_isolated_top(isolated_ranked, TOP_K)

if __name__ == "__main__":
    main()