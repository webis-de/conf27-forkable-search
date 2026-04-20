#!/bin/sh
set -e

DATASET=$1
export DATASET=$DATASET

if [ -z "$DATASET" ]; then
  echo "Usage: docker run IMAGE cranfield | nfcorpus | argsme"
  exit 1
fi

mkdir -p /public

echo "Generating HTML from $DATASET with Python"
python3 /app/generateHtml.py "$DATASET"

cp /app/index.html /app/dist/index.html

echo "Running Pagefind indexing"
START=$(date +%s%3N)
python3 /app/trackPagefind.py
END=$(date +%s%3N)
DURATION=$((END - START))
export INDEX_TIME_MS=$DURATION

python3 /app/analyzeIndex.py

echo "Starting server"
serve /app/dist -l 3000 &
SERVER_PID=$!

python3 runQueries.py
python3 evaluate.py

wait $SERVER_PID