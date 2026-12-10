# Code for the Paper on "Forkable Search Engines" (Under Review)

[![tests](https://github.com/webis-de/conf27-forkable-search/actions/workflows/tests.yml/badge.svg)](https://github.com/webis-de/conf27-forkable-search/actions/workflows/tests.yml)
[![coverage](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/webis-de/conf27-forkable-search/badges/coverage.json)](https://github.com/webis-de/conf27-forkable-search/actions/workflows/tests.yml)

**Attention:** The paper associated to this repository is currently under review.

This repository contains `forkbench`, the evaluation harness of the paper. It evaluates a static, client-side search engine ([Pagefind](https://pagefind.app)) in a real browser: it turns a corpus into a static site, builds the index, drives it with headless Chromium, and reports effectiveness (MAP, nDCG, ...), bytes transferred, and latency.

## Repository organization

| Path | Content |
|---|---|
| `forkbench/` | The Python (Click) CLI and its pipeline stages |
| `experiments/` | Experiment definitions (YAML), e.g., `cranfield.yaml` |
| `tests/` | Unit tests (run in CI, with coverage) |
| `paper/` | LaTeX sources of the paper |
| `desires-prototyping/` | Call for papers and story notes for the submission |
| `Dockerfile` | Image with Pagefind, Chromium/Playwright, and `forkbench` |
| `.github/workflows/` | CI: runs the tests and publishes the coverage badge |
| `runs/` | Results of experiments (generated, git-ignored) |

The remaining top-level files (`runQueries.py`, `evaluate.py`, `pipeline.py`, `plotter.py`, `generateHtml.*`, ...) are the original scripts the harness grew out of. `forkbench` supersedes them.

## Installation

`forkbench` needs Pagefind, Chromium and Playwright, which the Docker image ships. We recommend using the image:

```
docker build -t thesis-pagefind .
```

Inside the image (or a dev container based on it) `forkbench` is on the `PATH`. Outside, install it with `pip install -e .`, provide Pagefind (`FORKBENCH_PAGEFIND`) and Playwright's Chromium yourself.

## Usage

Run a command through Docker (results land in `runs/`):

```
docker run --rm -it --user "$(id -u):$(id -g)" -v "$PWD:/work" -v forkbench-cache:/cache \
    thesis-pagefind run experiments/cranfield.yaml
```

Inside the container, this is just `forkbench run experiments/cranfield.yaml`. The commands are:

| Command | Purpose |
|---|---|
| `forkbench build` | dataset → static HTML → Pagefind index |
| `forkbench query` | run the queries in headless Chromium → TREC run files and efficiency metrics |
| `forkbench eval` | score the run files → metrics and `summary.csv` |
| `forkbench run` | `build` + `query` + `eval` |
| `forkbench report runs/<name>` | compare results (`-f table\|csv\|md`) |

Every stage is cached in `runs/<name>/` and only recomputed if its configuration changed (`--force` overrides this).

### Configuration

Experiments are YAML files; any key can be overridden with `-s key=value` (comma-separated values expand to a grid), and `-n <name>` keeps runs side by side:

```
forkbench run experiments/cranfield.yaml -n cranfield-pl -s ranking.pageLength=0.5,0.85 -s query.limit=20
```

`--dry-run` shows what would be executed.

### Datasets

Any [ir_datasets](https://ir-datasets.com) id works, e.g. `-d cranfield`. Datasets of the [lsr-benchmark](https://github.com/reneuir/lsr-benchmark) are downloaded from TIRA with the prefix `lsr-benchmark/`:

```
forkbench run -d lsr-benchmark/trec-28-deep-learning-passages-20250926-training
```

### Query strategies

Pagefind only returns pages containing *all* query terms. `query.strategy` changes how queries are sent:

- `and` (default): the query is sent unchanged.
- `stopwords`: removes stopwords, punctuation, and terms shorter than `query.min_term_length` first (custom list via `query.stopwords: path/to/file`).

```
forkbench run -d cranfield -n cranfield-stop -s query.strategy=stopwords
```

## Development

Tests run in Docker, like everything else:

```
docker run --rm --entrypoint python3 -v "$PWD:/work" -w /work thesis-pagefind \
    -m pytest --cov=forkbench --cov-report=term-missing
```
