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

`build`, `query`, `eval` and `run` accept several experiment files, e.g. `forkbench run experiments/*.yaml` runs all experiments one after another (a failing one is reported at the end and does not stop the others).

Every stage is cached in `experiments/data/<name>/` and only recomputed if its configuration changed (`--force` overrides this).

## Configuration

Experiments are YAML files; any key can be overridden with `-s key=value` (comma-separated values expand to a grid), and `-n <name>` keeps runs side by side:

```
forkbench run experiments/cranfield.yaml -n cranfield-pl -s ranking.pageLength=0.5,0.85 -s query.limit=20
```

`--dry-run` shows what would be executed.

## Datasets

Any [ir_datasets](https://ir-datasets.com) id works, e.g. `-d cranfield`. Datasets of the [lsr-benchmark](https://github.com/reneuir/lsr-benchmark) use the prefix `lsr-benchmark/`. They are downloaded from TIRA on the host, where you are logged in (`pip install tira`, `tira-cli login`; private test datasets require this), and cached in `experiments/data/.datasets/`, which the container reads:

```
forkbench run -d lsr-benchmark/trec-28-deep-learning-passages-20250926-training
```

## Document and query representations

Pagefind only returns pages containing *all* query terms, so which text is indexed and which text is sent matters. Both are configured as named *representations*, each a list of steps applied in order to the whitespace-separated terms:

| Step | Effect |
|---|---|
| `lowercase` | lowercase the text |
| `strip_punct` | strip punctuation around terms, drop pure punctuation |
| `stopwords` / `{stopwords: path/to/list.txt}` | remove stopwords (built-in list or your own, one per line) |
| `{min_length: n}` | drop terms shorter than `n` |
| `{first: n}` | keep only the first `n` terms |

Queries that become empty fall back to the original text. Qrels and queries are read from the dataset and never written to the output.

```yaml
docs:
  representations:
    raw: []
    nostop: [stopwords]
    first50: [{first: 50}]
    first50-nostop: [stopwords, {first: 50}]   # order matters
query:
  representations:
    raw: []
    nostop: [strip_punct, stopwords, {min_length: 2}]
```

Instead of listing representations one by one, a `matrix` expands to all combinations of its values (`docs.matrix` and `query.matrix`; the steps keep the key order, `null`/`false` skips a step, `true` uses it without argument). The example files use this to define 12 document and 4 query representations:

```yaml
docs:
  matrix:
    stopwords: [false, true]      # -> raw, nostop
    first: [null, 10, 25, 50]     # -> raw, first10, ..., nostop, nostop-first10, ...
```

Every document representation gets its own index; every query representation is run against every index (documents × queries × ranking). Representations are best defined in YAML, as `-s` is awkward for lists. Results are written to:

```
experiments/data/<name>/<host>/rep-<N>/
  manifest.json, summary.csv
  <doc_rep>/index.json                    # points to the site in experiments/sites
  <doc_rep>/<query_rep>/runs/, metrics/   # TREC run files and metrics per ranking config

experiments/sites/<dataset>/<doc_rep>-<hash>/
  index.json, site/                       # site/ holds the HTML and the Pagefind index
```

`<host>` names the machine (`--host`, or `$FORKBENCH_HOST`, or the hostname; the CLI passes the host's name into Docker). `--repetitions N` (default 1) repeats the query runs N times, as `rep-1` … `rep-N`; effectiveness is identical, timings and transfer vary. Existing repetitions are kept, so rerunning with a larger N only adds the missing ones. `forkbench report` and `analysis/pareto.py` average the repetitions of a host (`report --per-repetition` lists them separately, `--host` selects a machine; `<column>_std` holds the standard deviation). Results from before this layout (without `<host>/rep-N`) are not found.

All sites live in `experiments/sites` (config key `sites`). The hash covers everything that influences the index, so experiments with the same dataset and document setup share one site. `forkbench serve experiments/sites/<dataset>/<doc_rep>-<hash>` serves a site directly; `forkbench serve experiments/data/<name> -d <doc_rep>` serves one document representation (`-d` can be omitted if there is only one).

## Plots

Pareto frontiers (effectiveness vs. index size, data transfer and latency) of a finished experiment are plotted on the host, no Docker needed (`pip install matplotlib click`):

```
python3 analysis/pareto.py experiments/data/trec-28-deep-learning-passages
```

The plots and the runs on each frontier are written to `<experiment>/<host>/plots/` (`--host` if there are several); see `--help` for the metrics and costs.
