"""Serve a built run so that its search engine can be tried out in a browser."""

import functools
import http.server
import json
from pathlib import Path

SEARCH_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>forkbench search</title>
<style>
  body { font: 16px/1.4 system-ui, sans-serif; max-width: 50rem; margin: 2rem auto; padding: 0 1rem; }
  input { width: 100%; padding: .6rem; font-size: 1.1rem; box-sizing: border-box; }
  #meta { color: #666; margin: .6rem 0; font-size: .9rem; }
  li { margin-bottom: 1rem; } p { margin: .2rem 0; }
</style>
</head>
<body>
<input id="q" type="search" placeholder="Search..." autofocus>
<div id="meta"></div>
<ol id="results"></ol>
<script type="module">
const ranking = __RANKING__;
const pagefind = await import('/pagefind/pagefind.js');
if (Object.keys(ranking).length) await pagefind.options({ ranking });
await pagefind.init();

const input = document.getElementById('q');
const meta = document.getElementById('meta');
const list = document.getElementById('results');
let latest = 0;

input.addEventListener('input', async () => {
  const id = ++latest;
  const q = input.value.trim();
  list.innerHTML = '';
  if (!q) { meta.textContent = ''; return; }
  const t0 = performance.now();
  const search = await pagefind.search(q);
  const shown = await Promise.all(search.results.slice(0, 20).map(r => r.data()));
  if (id !== latest) return;
  const ms = Math.round(performance.now() - t0);
  meta.textContent = `${search.results.length} results in ${ms} ms` +
    (Object.keys(ranking).length ? ` | ranking: ${JSON.stringify(ranking)}` : '');
  for (const d of shown) {
    const li = document.createElement('li');
    const a = document.createElement('a');
    a.href = d.url;
    a.textContent = d.meta.title;
    const p = document.createElement('p');
    p.innerHTML = d.excerpt;
    li.append(a, p);
    list.append(li);
  }
});
</script>
</body>
</html>
"""


def search_page(ranking):
    return SEARCH_PAGE.replace("__RANKING__", json.dumps(ranking))


class Handler(http.server.SimpleHTTPRequestHandler):
    """Serves the site directory; `/` and `/search.html` are generated, so the site stays untouched."""

    def __init__(self, *args, page, **kwargs):
        self.page = page.encode("utf-8")
        super().__init__(*args, **kwargs)

    def do_GET(self):
        if self.path.split("?")[0] in ("/", "/search.html"):
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(self.page)))
            self.end_headers()
            self.wfile.write(self.page)
        else:
            super().do_GET()

    def log_message(self, *args):
        pass


def make_server(site, host, port, ranking=None):
    handler = functools.partial(Handler, directory=str(site), page=search_page(ranking or {}))
    return http.server.ThreadingHTTPServer((host, port), handler)


def find_site(path, doc_rep=None):
    """The site to serve: a site directory, a shared site entry (<sites>/<dataset>/<rep>-<hash>) or an experiment.

    For an experiment, `doc_rep` selects the document representation (optional if there is only one)."""
    path = Path(path)
    if (path / "pagefind").is_dir():
        return path
    if (path / "site" / "pagefind").is_dir():
        return path / "site"
    built = {}
    for info in sorted([*path.glob("*/index.json"), *path.glob("*/rep-*/*/index.json")]):
        site = (json.loads(info.read_text(encoding="utf-8")) or {}).get("site")
        if site and (Path(site) / "pagefind").is_dir():
            built.setdefault(info.parent.name, Path(site))
    if doc_rep is None:
        if len(built) > 1:
            raise ValueError(f"{path} has several document representations ({', '.join(sorted(built))}); choose one with --docs")
        doc_rep = next(iter(built), None)
    if doc_rep is None or doc_rep not in built:
        raise ValueError(f"No built index in {path}" + (f" for '{doc_rep}'" if doc_rep else "") + "; run `forkbench build` first")
    return built[doc_rep]


def parse_ranking(pairs):
    ranking = {}
    for pair in pairs:
        key, _, value = pair.partition("=")
        try:
            ranking[key.strip()] = float(value)
        except ValueError:
            raise ValueError(f"Invalid ranking option '{pair}', expected KEY=NUMBER") from None
    return ranking
