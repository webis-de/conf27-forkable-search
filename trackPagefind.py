import os
import subprocess
from tirex_tracker import start_tracking, stop_tracking

dataset = os.environ.get("DATASET", "unknown")
output = f"/output/{dataset}/pagefind-tracking.txt"

tracker = start_tracking()

subprocess.run(
    ["npx", "pagefind", "--site", "dist", "--output-subdir", "pagefind"],
    check=True
)

result = stop_tracking(tracker)

os.makedirs(os.path.dirname(output), exist_ok=True)

with open(output, "w", encoding="utf-8") as f:
    f.write(str(result))

print(f"TIREx metrics written to {output}")