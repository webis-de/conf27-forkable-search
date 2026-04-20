import glob
import json
import os
import matplotlib.pyplot as plt

BASE_DIR = r"C:/Users/Anwender/ir_runs/cranfield"

MODE = "cached"

OUTPUT_FILE = f"scatter_{MODE}.png"

# =========================
# LOAD DATA
# =========================

metrics_files = glob.glob(os.path.join(BASE_DIR, "metrics_*.json"))

latencies = []
ndcgs = []
maps = []

for path in metrics_files:
    try:
        with open(path, "r", encoding="utf-8") as f:
            m = json.load(f)
    except Exception as e:
        print(f"Skipping {path}: {e}")
        continue

    try:
        if MODE == "cached":
            latency = m["cached_benchmark"]["queries"]["total_query"]["avg_latency_ms"]
        elif MODE == "isolated":
            latency = m["isolated"]["queries"]["total_query"]["avg_latency_ms"]
        else:
            raise ValueError("MODE must be 'cached' or 'isolated'")

        ndcg = m["effectiveness"]["ndcg"]
        map_ = m["effectiveness"]["map"]

        latencies.append(latency)
        ndcgs.append(ndcg)
        maps.append(map_)

    except KeyError as e:
        print(f"Skipping {path}: missing key {e}")
        continue

print(f"Loaded {len(latencies)} data points")

plt.figure(figsize=(8, 6))

scatter = plt.scatter(
    latencies,
    ndcgs,
    c=maps,
)

cbar = plt.colorbar(scatter)
cbar.set_label("MAP")

plt.xlabel("Latency (ms)")
plt.ylabel("nDCG")
plt.title(f"Antique {MODE.capitalize()} Effectiveness vs Efficiency Trade-off")

plt.grid(True)

plt.savefig(OUTPUT_FILE, dpi=300, bbox_inches="tight")
plt.show()