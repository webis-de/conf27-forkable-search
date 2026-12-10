# Code for the Paper on "Forkable Search Engines" (Under Review)

[![tests](https://github.com/webis-de/conf27-forkable-search/actions/workflows/tests.yml/badge.svg)](https://github.com/webis-de/conf27-forkable-search/actions/workflows/tests.yml)
[![coverage](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/webis-de/conf27-forkable-search/badges/coverage.json)](https://github.com/webis-de/conf27-forkable-search/actions/workflows/tests.yml)

**Attention:** The paper associated to this repository is currently under review.

The repository is organized as follows:

| Path | Content |
|---|---|
| `forkbench/` | An CLI to run the efficiency/effectiveness experiments reported in the paper |
| `experiments/` | Experiment definitions , data, etc. |
| `analysis/` | Standalone analysis scripts |
| `tests/` | Unit tests (run in CI, with coverage) |

## Installation

The CLI `forkbench` that we use to run our experiments can be installed via:

```
pip3 install -e .
```

Please next check that everything is available on your machine via:

```
forkbench verify-installation
```

## Usage

Run a command through Docker (results land in `experiments/data/`):

```
docker run --rm -it --user "$(id -u):$(id -g)" -v "$PWD:/work" -v forkbench-cache:/cache \
    forkbench run experiments/cranfield.yaml
```

Inside the container, this is just `forkbench run experiments/cranfield.yaml`. The commands are:

| Command | Purpose |
|---|---|
| `forkbench build` | dataset → static HTML → Pagefind index |
| `forkbench query` | run the queries in headless Chromium → TREC run files and efficiency metrics |
| `forkbench eval` | score the run files → metrics and `summary.csv` |
| `forkbench run` | `build` + `query` + `eval` |
| `forkbench report experiments/data/<name>` | compare results (`-f table\|csv\|md`) |

Every stage is cached in `experiments/data/<name>/` and only recomputed if its configuration changed (`--force` overrides this).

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
docker run --rm --entrypoint python3 -v "$PWD:/work" -w /work forkbench \
    -m pytest --cov=forkbench --cov-report=term-missing
```
