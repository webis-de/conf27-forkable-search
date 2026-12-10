# Experiments

Experiment definitions (YAML) live in this directory, results are written to `experiments/data/<name>/` (git-ignored). Run them with the `forkbench` CLI, see the [main README](../README.md) for the installation.

The commands are:

| Command | Purpose |
|---|---|
| `forkbench build` | dataset → static HTML → Pagefind index |
| `forkbench query` | run the queries in headless Chromium → TREC run files and efficiency metrics |
| `forkbench eval` | score the run files → metrics and `summary.csv` |
| `forkbench run` | `build` + `query` + `eval` |
| `forkbench report experiments/data/<name>` | compare results (`-f table\|csv\|md`) |
| `forkbench serve experiments/data/<name>` | try the search engine of a built run in your browser (`-p` port, `-r pageLength=0.5` ranking) |

Every stage is cached in `experiments/data/<name>/` and only recomputed if its configuration changed (`--force` overrides this).

## Configuration

Experiments are YAML files; any key can be overridden with `-s key=value` (comma-separated values expand to a grid), and `-n <name>` keeps runs side by side:

```
forkbench run experiments/cranfield.yaml -n cranfield-pl -s ranking.pageLength=0.5,0.85 -s query.limit=20
```

`--dry-run` shows what would be executed.

## Datasets

Any [ir_datasets](https://ir-datasets.com) id works, e.g. `-d cranfield`. Datasets of the [lsr-benchmark](https://github.com/reneuir/lsr-benchmark) are downloaded from TIRA with the prefix `lsr-benchmark/`:

```
forkbench run -d lsr-benchmark/trec-28-deep-learning-passages-20250926-training
```

## Query strategies

Pagefind only returns pages containing *all* query terms. `query.strategy` changes how queries are sent:

- `and` (default): the query is sent unchanged.
- `stopwords`: removes stopwords, punctuation, and terms shorter than `query.min_term_length` first (custom list via `query.stopwords: path/to/file`).

```
forkbench run -d cranfield -n cranfield-stop -s query.strategy=stopwords
```
