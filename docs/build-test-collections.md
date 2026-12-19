# Building test collections (topics + qrels) for the subcorpora

> **For a coding agent.** Start with: *"Please do `docs/build-test-collections.md` for the subcorpus `NAME`."*
> Adapted from the step [Agent-created training corpus](https://github.com/tira-io/teaching-ir-with-shared-tasks/blob/main/teaching.md#agent-created-training-corpus-agent-only-step) of `teaching.md` (topics as TREC-style XML, pooling, agent judgments, export). Differences: one test collection per subcorpus, exactly 25 information needs each, pooled from the TIRA baselines with the `teaching-ir` tool, and the output is a TIRA dataset in the layout of `ir-ws26-student-topics`, so that retrieval and evaluation run as in TIRA.

Subcorpora (from `scripts/extract_subcorpora.py`): `film-noir`, `crime-movies`, `information-retrieval`, `computer-science`, `cities-thuringia`, `cities-germany`; and the Food.com recipe subcorpora from `scripts/extract_recipes.py`: `recipes`, `recipes-italian`, `recipes-healthy`, `recipes-vegan` (documents are recipes with description, ingredients, steps, time, tags; the TIRA dataset is then `data/tira/NAME/`, not `wikipedia-NAME`). Do this for each one separately. `teaching-ir` is installed in the venv of `/home/maik/workspace/teaching-ir-with-shared-tasks` (this venv is the one exception to "use Docker"; the tool itself runs the retrieval models in Docker). Below, `TIR=/home/maik/workspace/teaching-ir-with-shared-tasks` and `teaching-ir` means `$TIR/venv/bin/teaching-ir`. `COURSE` is `data/courses/NAME`.

Tell the human before each phase what you are about to do and afterwards what happened (counts, paths). Do not skip the confirmation in phase 2.

## Phase 0: Preconditions and course directory
`data/subcorpora/NAME.jsonl` must exist (otherwise run `python3 scripts/extract_subcorpora.py`). Check Docker with `teaching-ir`'s `tira-cli verify-installation --local-only`. Then create the course directory (documents and `config.json`; the one topics file is used as student and agent topics, and the agent runs are the course runs):

```shell
python3 scripts/tira_dataset.py prepare NAME
```

## Phase 1: Explore
Skim the corpus (`COURSE/documents/NAME/documents.jsonl`: `docno`, `url`, `title`, `text`; grep for keywords, read titles and a sample) to see which themes it covers.

## Phase 2: Draft 25 topics, get confirmation
Write exactly **25** topics to `COURSE/topics.xml`, numbered `1`..`25`:

```xml
<topics>
 <topic number="1">
  <title>short keyword query, as a user would type it</title>
  <description>one sentence: the information need</description>
  <narrative>what counts as relevant and what does not</narrative>
 </topic>
</topics>
```

Rules:
- Every topic must be answerable by documents of *this* subcorpus (check with a keyword search), ideally by 3 or more.
- Spread the topics over the themes of the subcorpus: entities, events, people, concepts, and a few broader or harder needs. Mix title styles (keywords, questions).
- The narrative must state explicitly what is **not** relevant (e.g., passing mentions, list or category pages).
- Topics must be distinct (no near-duplicates). Write in English.

Show number, title, and description of all 25 topics to the human, and revise until they explicitly confirm.

## Phase 3: Run the TIRA baselines (needs Docker; can take a while)
```shell
teaching-ir run-retrieval COURSE
```
This builds the index and runs the 14 PyTerrier models (BM25, DFIC, ..., TF_IDF) on the topic titles; runs are in `COURSE/retrieval/runs/<model>/output/run.txt`.

## Phase 4: Pool
```shell
teaching-ir pool-agent-documents --pooling-depth 20 COURSE
```
Writes `COURSE/agent-judgment-pool.jsonl` from the top 20 of all 14 runs (it never overwrites; delete the file to re-pool). Report the number of pooled documents. Use another depth only if the pool is unreasonably large or has too few relevant documents.

## Phase 5: Judge
Judge every pooled pair yourself, reading the document and the narrative:

```shell
python3 $TIR/scripts/agent_judge_helper.py COURSE status
python3 $TIR/scripts/agent_judge_helper.py COURSE pending --limit 10
echo '{"query_id": "1", "doc_id": "123", "label": 1}' | python3 $TIR/scripts/agent_judge_helper.py COURSE judge
```

Label `1` is relevant, `0` is not (respect what the narrative excludes). Repeat until nothing is pending (resumable). Every topic should have at least one relevant document; if one has none, replace the topic and rerun phases 3 to 5 for it, and tell the human. Then write the qrels:

```shell
python3 $TIR/scripts/agent_judge_helper.py COURSE qrels
```

## Phase 6: Export as a TIRA dataset
```shell
python3 scripts/tira_dataset.py build NAME
```
Writes `data/tira/wikipedia-NAME/` (layout of `ir-ws26-student-topics`): `corpus.jsonl.gz` (`docno`, `text` = title + text), `queries.jsonl`, `queries.xml`, `qrels.txt`, and `README.md` with the TIRA config (measures `nDCG@10`, `P@10`). Report topics, judgments, and relevant documents per topic.

## Phase 7: Submit to TIRA (ask the human first)
```shell
tira-cli dataset-submission --path data/tira/wikipedia-NAME --task TBD --split train --dry-run
```
The task is `TBD` until the human names it. Retrieval systems are then run on `inputs` (corpus + queries) and evaluated against `truths` (qrels).
