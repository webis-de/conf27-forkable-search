import os
import json

DATASET = os.getenv("DATASET", "unknown")
INDEX_TIME_MS = int(os.getenv("INDEX_TIME_MS", "0"))

output_path = f"/output/{DATASET}"
os.makedirs(output_path, exist_ok=True)

def get_index_size(path="/app/dist/pagefind"):
    total_size = 0
    for dirpath, _, filenames in os.walk(path):
        for f in filenames:
            fp = os.path.join(dirpath, f)
            total_size += os.path.getsize(fp)
    return total_size

stats = {
    "index_time_ms": INDEX_TIME_MS,
    "index_size_bytes": get_index_size()
}

with open(f"{output_path}/stats.json", "w") as f:
    json.dump(stats, f, indent=2)

print(stats)