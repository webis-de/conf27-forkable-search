#!/usr/bin/env bash
# Starts the website dev server in Docker (no local Node needed).
# Usage: ./start.sh [port]   (default 4321)
set -euo pipefail
cd "$(dirname "$0")"
PORT="${1:-4321}"

# The demo searches real Pagefind indexes (built with forkbench, a few minutes the first time)
if [ ! -d public/indexes ]; then
  docker run --rm --entrypoint python3 --user "$(id -u):$(id -g)" -e HOME=/tmp \
    -v "$PWD/..:/work" -w /work forkbench website/scripts/build-indexes.py
fi

echo "Serving on http://localhost:${PORT}"
TTY=""; [ -t 0 ] && TTY="-it"
docker run --rm $TTY \
  --user "$(id -u):$(id -g)" \
  -e HOME=/tmp \
  -p "${PORT}:4321" \
  -v "$PWD:/site" -w /site \
  node:22-slim \
  sh -c "npm install --no-audit --no-fund && npm run dev"
