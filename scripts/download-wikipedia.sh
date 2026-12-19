#!/usr/bin/env bash
# Downloads English Wikipedia (wikimedia/wikipedia, 20231101.en, ~11.6 GB parquet) from Hugging Face.
# Runs in Docker (no local Python needed). Resumable: re-run after an interruption.
# Usage: scripts/download-wikipedia.sh [target-dir]   (default: data/wikipedia-en)
set -euo pipefail

TARGET="${1:-data/wikipedia-en}"
mkdir -p "$TARGET"
TARGET_ABS="$(cd "$TARGET" && pwd)"

docker run --rm -u "$(id -u):$(id -g)" -e HOME=/tmp \
  -v "$TARGET_ABS":/out \
  python:3.12-slim bash -c '
    pip install --quiet --no-cache-dir --target /tmp/pylib huggingface_hub &&
    PYTHONPATH=/tmp/pylib python - <<EOF
from huggingface_hub import snapshot_download
snapshot_download(
    repo_id="wikimedia/wikipedia",
    repo_type="dataset",
    allow_patterns=["20231101.en/*.parquet"],
    local_dir="/out",
)
EOF
  '

echo "Done: $TARGET/20231101.en/ (columns: id, url, title, text)"
