# Forkable Search website

Minimal Astro landing page: pick a git branch (a ranking), search a client-side sharded index, see how each fork ranks the same query.

Docker-based workflow (no local Node needed):

```
docker run --rm -it -p 4321:4321 -v "$PWD:/site" -w /site node:22-slim sh -c "npm install && npm run dev"
docker run --rm -v "$PWD:/site" -w /site node:22-slim sh -c "npm install && npm run build"
```

For GitHub Pages, build with `SITE_BASE=/<repo>/`. The demo corpus is in `src/data/corpus.json`; `scripts/build-index.mjs` generates the shards into `public/index/` (git-ignored).
