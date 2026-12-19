# Experiments

Experiment definitions (YAML) live in this directory, results are written to `experiments/data/<name>/` (git-ignored). Run them with the `forkbench` CLI, see the [main README](../README.md) for the installation.

The commands are:

| Command | Purpose |
|---|---|
| `forkbench sample` | write the document ids and qrels of a sampled corpus (`docs.sample`) |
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

A local directory in the TIRA dataset layout (`corpus.jsonl.gz`, `queries.jsonl`, `qrels.txt`) works as well, so no download is needed. `experiments/wikipedia-<name>.yaml` use the six Wikipedia test collections built with `docs/build-test-collections.md` (`film-noir`, `crime-movies`, `information-retrieval`, `computer-science`, `cities-thuringia`, `cities-germany`; 25 topics each):

```
forkbench run experiments/wikipedia-film-noir.yaml
```

`experiments/recipes{,-italian,-healthy,-vegan}.yaml` do the same for four Food.com recipe collections (`scripts/extract_recipes.py`, data from Majumder et al., EMNLP 2019; 25 topics each).

### Corpus size (`experiments/scaling/`)

The lsr-benchmark corpora are already pools (judged documents plus the top-100 of the TREC system runs, 150 for robust and 200 for TREC 33 RAG), so unjudged documents are realistic distractors. `docs.sample` indexes a seeded subset of the corpus:

```yaml
docs:
  sample: {size: 10000, seed: 42, judged_share: 0.75, min_relevant: 10}   # all but size are optional
eval:
  restrict_qrels: true
```

Every query first gets `min_relevant` of its relevant documents (all it has, if fewer). `judged_share` of the documents are judged ones, drawn per query in round-robin order so that every query keeps judgements at every size; the rest are random unjudged documents. The subsets are nested: a larger size contains every smaller one. If there are fewer judged documents than requested, all of them are used. The ids and the qrels of every sample are persisted in `<output>/<name>/sample/` (`doc_ids.txt`, `qrels.txt`, `sample.json`) the first time they are needed, e.g. by `forkbench sample experiments/scaling/*.yaml`; they are reused while the sample parameters are unchanged, and `qrels.txt` is what is evaluated against. `restrict_qrels` ignores the judgements of documents that are not indexed and drops queries with fewer than `min_relevant` relevant documents (at least one), so every size is scored on the same queries and the scores are comparable. With `min_relevant: 10` that leaves 46 of 50 queries for trec-18, 47 of 50 for trec-22 and robust, 42 of 43 for trec-28 and 84 of 89 for trec-33. `experiments/scaling/<experiment>-<size>.yaml` has sizes 5000 to 30000 (step 5000) for the five TREC experiments, with the same representations as the full ones; run them with `forkbench run experiments/scaling/*.yaml`.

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
