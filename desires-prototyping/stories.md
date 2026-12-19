# DESIRES 2027 story: Forkable Search Engines – search you can fork and own

Abstract deadline: 2026-12-17 (AoE). Format: 2–5 pages (with references), IRRJ template. See `cfp.md`.

## One-sentence pitch

Search is the one layer of the web we cannot fork: we fork code, sites, datasets and even model weights, but we rent search. We argue that a static search engine on free hosting can be forked, owned and bent to a community's values. We study what such engines can credibly deliver by measuring which retrieval approach is effective and efficient in which scenario.

## The story arc

1. **The gap.** Forking is the great enabler of open culture (software, wikis, open-weights models, Mastodon instances). Search stays centralized: someone else's index, someone else's ranking, someone else's definition of relevance. Even "open" search means calling an API. If a provider changes, monetizes or disappears, we have no recourse.
2. **The enabling shift.** A search engine can now be a static artifact: a prebuilt index chunked into files, plus a small client-side engine (WASM/JS). It runs on GitHub Pages, Cloudflare Pages or any CDN, at no cost within the free budgets, with no server, accounts or tracking. This is already how a lot of the long tail of the web is searched. Nobody has asked what it means for IR.
3. **The reframing: a search engine is a repository.**
   - corpus → data directory
   - ranking → a small, readable config (field weights, term-frequency saturation, length normalization, stopwords, synonyms, boosts)
   - UI → templates
   - evaluation → test queries and judgments in the repo
   - deployment → CI (build the index on push)

   A fork changes any of these. A diff between two forks shows exactly how their values differ.
4. **Why "values" is the point.** Ranking is a value judgment. A school fork prefers age-appropriate sources, a regional archive prefers local authority, a feminist or indigenous collection rejects a popularity notion of relevance, and a medical community fork prefers evidence level. Today these communities can only petition a platform. With a forkable engine they edit a file and publish. Ranking becomes legible policy, not a hidden model.
5. **The honest question.** What can you really fork and own? Free hosting caps size and bandwidth, the browser caps compute, and the user's device caps the cold-start download. So the research question is a *retrieval envelope*: for a given scenario (corpus size, document length, query type, byte and build budget), which retrieval approach is effective enough and cheap enough to be forkable? Our measurements are the first map of that envelope.
6. **The provocation for the room.** (a) Should IR evaluation include a forkability axis alongside effectiveness and efficiency? (b) If every community can fork its own engine, who is accountable for what it returns? (c) Is "good enough, owned" better than "best, rented"? Debate-worthy and uncomfortable.

## What makes it a really good story

- **A memorable slogan and claim:** "Search is the last layer of the web we can't fork." One slide, one sentence.
- **A concrete five-minute demo** (see below). Seeing two forks give different top results for the same query is more convincing than any argument.
- **Real numbers behind the vision**, so it isn't hand-waving: effectiveness (MAP/nDCG) against bytes per query, cold-start download, index size and build time, across three very different corpora (Cranfield: small technical abstracts; NFCorpus: medical; ArgsMe: argumentative web text, large).
- **A constraint that makes it scientific:** the free-tier budget. "Effective *within* a free tier" is a precise, testable claim, not "efficient" in the abstract.
- **A tension reviewers can argue about:** user autonomy vs responsibility, simplicity vs effectiveness, a lexical baseline vs a semantic future.
- **A research agenda with named open problems** (below), which is exactly the DESIRES "position statement and research agenda" form.

## Demo (hands-on, ~5 minutes)

1. A template repository: `corpus/`, `ranking.yml`, `ui/`, a CI workflow, and a `tests/` folder of queries with expected results.
2. Fork it. Replace or add documents. Change `ranking.yml` (e.g. weight titles heavily, prefer short documents, add a synonym list).
3. Push. CI builds the index and deploys to Pages, live in minutes.
4. Side by side: upstream and the fork return different rankings for the same query. A byte counter shows the cost. The visitor can fork it from their laptop during the session.

Value-laden examples to prepare (pick one corpus we can legally use, ideally from the three datasets):
- **Argument search (ArgsMe):** a fork that boosts documents with structured premises and sources vs one that prefers concise claims.
- **Medical (NFCorpus):** a fork for patients (readable, short) vs one for clinicians (technical).

## Evidence the project can already supply

- Ranking parameter grid → effectiveness and cost trade-offs (the grid in `runQueries.py` is literally the set of "value knobs").
- Cold vs cached sessions → what a first-time visitor pays versus a returning one.
- Index size, build time, CPU/RAM → whether the build fits free CI minutes and the artifact fits free hosting.
- PyTerrier baselines → a server-side reference to show how much effectiveness a forkable engine gives up (or doesn't).

**To produce before the deadline:**
- Run the full grid on all three datasets in Docker.
- One figure: the retrieval envelope (effectiveness vs bytes per query, per corpus, with the free-tier line marked).
- One figure or table: how much the rankings of two "value forks" diverge (e.g. rank correlation or overlap@10 between two configs on the same queries), to show that forking meaningfully changes results.
- A table of current free-tier limits (repo size, site size, bandwidth, build minutes) for GitHub Pages and Cloudflare Pages, verified and dated.

## Open challenges (the research agenda)

1. **Retrieval envelope:** size and scenario thresholds beyond which lexical static search stops being enough; where client-side semantic search (small embedding models, quantized or sharded indexes) becomes feasible.
2. **Forkability as a measurable property:** time-to-fork, lines changed to alter a value, fork distance between two engines, and the cost per fork to its owner.
3. **Evaluation travels with the fork:** judgments and test queries live in the repository, so ranking changes are regression-tested ("test-driven ranking values").
4. **Upstream and merge:** pull requests for relevance (merging synonym lists, judgments, corrections) between forks.
5. **Federation without servers:** discovering and searching across many forks (a search over searches).
6. **Trust, spam and accountability:** what stops a fork from manipulating, and how a user knows which fork's values they are getting. Provenance and transparency of rankings as first-class features.
7. **Updates and freshness:** rebuild cost for changing corpora within free CI limits.

## Candidate titles

- *Search You Can Fork and Own: Forkable Search Engines for Communities*
- *Forkable Search Engines: What Can a Community Own for Free?*
- *The Last Layer We Can't Fork: Toward Forkable Search Engines*
- *Forkable Search Engines for Values: A Retrieval Envelope for Free Hosting*

## Risks and how to answer them

- **"This is just a static site search library."** The contribution is the reframing (engine = repository, ranking = policy), the free-tier retrieval envelope, and the agenda, not the library.
- **"Lexical only."** Say so explicitly. Make the envelope's upper edge the open question, and ideally add one contrast point (a small client-side embedding retriever on the smallest corpus).
- **"Forking is not the same as owning."** Own = control over corpus, ranking and deployment, and no dependence on a vendor API. Free hosting is still a platform dependency, but the artifact is portable to any static host. Mention this openly.
- **"Free tiers change."** Cite limits as of the date, and frame the budget as a parameter in the study.
- **"Values talk is vague."** Anchor with the concrete knobs in `ranking.yml` and the divergence figure.

## Abstract skeleton (target 4 pages)

1. **Introduction (0.5 p):** search is not forkable; the claim and the slogan.
2. **Forkable search engine model (0.75 p):** engine as repository, forking workflow, values as ranking policy; figure of the repo layout and pipeline.
3. **The free-hosting budget (0.5 p):** limits table, plus the constraint it puts on retrieval.
4. **Retrieval envelope (1 p):** setup (three corpora, ranking grid, cold vs cached, PyTerrier reference), the envelope figure, and the value-fork divergence result.
5. **Demo and what we ask of the room (0.5 p).**
6. **Research agenda and provocations (0.5 p).**
7. **References (0.25 p).**

## Open questions for us

- Which X do we put in the title: communities and values (recommended), long tail and sovereignty, or reproducibility?
- Do we build the template repository and CI demo before 2026-12-17, or describe it as planned? (A working fork demo makes the abstract much stronger.)
- Do we add a semantic retriever as a contrast point?
- Authors and the single presenter.
