// Query rewriting and measured searching for the demo; mirrors forkbench/transforms.py and forkbench/querying.py.

const EDGE_PUNCT = /^[^\p{L}\p{N}_]+|[^\p{L}\p{N}_]+$/gu;
const core = (term) => term.replace(EDGE_PUNCT, '');

/** Applies the steps of a forkbench query representation; an empty result falls back to the original text. */
export function rewriteQuery(text, steps, stopwords = []) {
  const stop = new Set(stopwords);
  let terms = text.split(/\s+/).filter(Boolean);
  for (const step of steps ?? []) {
    const [name, arg] = typeof step === 'string' ? [step, null] : Object.entries(step)[0];
    if (name === 'lowercase') terms = terms.map((t) => t.toLowerCase());
    else if (name === 'strip_punct') terms = terms.map(core).filter(Boolean);
    else if (name === 'stopwords') terms = terms.filter((t) => !stop.has(core(t).toLowerCase()));
    else if (name === 'min_length') terms = terms.filter((t) => [...t].length >= arg);
    else if (name === 'first') terms = terms.slice(0, arg);
    else throw new Error(`Unknown query step '${name}'`);
  }
  return terms.join(' ') || text;
}

/** The document id of a result URL such as `/pagefind-site/123.html`. */
export function docIdFromUrl(url) {
  const file = decodeURIComponent(url.split('?')[0].split('#')[0].split('/').pop() ?? '');
  return file.replace(/\.html$/, '');
}

/** Bytes fetched from `prefix` by requests that started at or after `since` (resource timing entries). */
export function transferredBytes(entries, prefix, since = 0) {
  return entries
    .filter((e) => e.name.startsWith(prefix) && e.startTime >= since)
    .reduce((sum, e) => sum + (e.encodedBodySize || e.transferSize || 0), 0);
}

export function formatStats({ found, total, ms, bytes }) {
  const n = (v) => v.toLocaleString('en');
  const kb = (bytes / 1000).toLocaleString('en', { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  return `Retrieved ${n(found)} of ${n(total)} documents in ${(ms / 1000).toFixed(2)} seconds (${kb} KB transferred)`;
}

/**
 * Searches a Pagefind module and loads the top `limit` results.
 * `since` is the time the index started loading (first search only), so that loading counts as well.
 * `bytesSince(t0)` returns the bytes fetched since t0, read after `settle`.
 */
export async function runSearch({ pf, text, steps, stopwords, limit = 10, since, now = () => performance.now(), bytesSince = () => 0, settle = () => new Promise((r) => setTimeout(r, 50)) }) {
  const t0 = since ?? now();
  const query = rewriteQuery(text, steps, stopwords);
  const search = await pf.search(query);
  const hits = await Promise.all(
    search.results.slice(0, limit).map(async (r) => {
      const data = await r.data();
      return { id: docIdFromUrl(data.url), excerpt: data.excerpt, score: r.score };
    }),
  );
  const ms = now() - t0;
  await settle(); // resource timing entries are published shortly after the responses end
  return { query, found: search.results.length, hits, ms, bytes: bytesSince(t0) };
}
