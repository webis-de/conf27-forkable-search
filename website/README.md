# Forkable Search website

Minimal Astro landing page: pick a git branch (a ranking), search a client-side sharded index, see how each fork ranks the same query.

Docker-based workflow (no local Node needed):

```
docker run --rm -it -p 4321:4321 -v "$PWD:/site" -w /site node:22-slim sh -c "npm install && npm run dev"
docker run --rm -v "$PWD:/site" -w /site node:22-slim sh -c "npm install && npm run build"
```

For GitHub Pages, build with `SITE_BASE=/<repo>/`. The demo corpus is in `src/data/corpus.json`; `scripts/build-index.mjs` generates the shards into `public/index/` (git-ignored).

## Start page: fork explorer

`src/pages/index.astro` renders the fork graph (bottom-up, details on the left) from `src/data/forks.json`.
The metrics and example rankings are real (`experiments/data`, gammaweb02, 96-run grid per corpus); only the fork structure, owners and dates are illustrative. Regenerate it from the repo root with
`docker run --rm --user $(id -u):$(id -g) -v "$PWD:/work" -w /work --entrypoint python3 forkbench website/scripts/build-forks.py`.
Run the site with `./start.sh`. The tutorial overlay opens on the first visit and via "Run the tutorial".
