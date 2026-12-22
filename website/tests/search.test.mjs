import { test } from 'node:test';
import assert from 'node:assert/strict';
import { rewriteQuery, docIdFromUrl, transferredBytes, formatStats, runSearch } from '../src/lib/search.js';

const STOP = ['the', 'a', 'is', 'how', "can't"];
const BEST = ['strip_punct', 'stopwords', { min_length: 3 }];

test('rewriteQuery strips punctuation, stopwords and short terms like forkbench', () => {
  assert.equal(rewriteQuery('How can I make banana-bread?', ['strip_punct'], STOP), 'How can I make banana-bread');
  assert.equal(rewriteQuery('How is the "chicken" soup?', BEST, STOP), 'chicken soup');
  assert.equal(rewriteQuery("can't stop", ['stopwords'], STOP), 'stop');
  assert.equal(rewriteQuery('go to it', [{ min_length: 3 }]), 'go to it');
});

test('rewriteQuery falls back to the original text when nothing is left', () => {
  assert.equal(rewriteQuery('the a is', BEST, STOP), 'the a is');
  assert.equal(rewriteQuery('plain query', []), 'plain query');
});

test('rewriteQuery rejects unknown steps', () => {
  assert.throws(() => rewriteQuery('x', ['stem']), /Unknown query step/);
});

test('docIdFromUrl extracts the id of a result page', () => {
  assert.equal(docIdFromUrl('/indexes/recipes/raw/123.html'), '123');
  assert.equal(docIdFromUrl('/a/b%2Fc.html?x=1#y'), 'b/c');
});

test('transferredBytes counts only index requests after the start', () => {
  const entries = [
    { name: 'http://h/indexes/r/raw/pagefind/pagefind.js', startTime: 5, encodedBodySize: 1000 },
    { name: 'http://h/indexes/r/raw/pagefind/index/a.pf_index', startTime: 20, encodedBodySize: 0, transferSize: 300 },
    { name: 'http://h/indexes/other/pagefind/x', startTime: 30, encodedBodySize: 999 },
    { name: 'http://h/indexes/r/raw/pagefind/fragment/1.pf_fragment', startTime: 40, encodedBodySize: 2000 },
  ];
  assert.equal(transferredBytes(entries, 'http://h/indexes/r/raw/', 10), 2300);
  assert.equal(transferredBytes(entries, 'http://h/indexes/r/raw/'), 3300);
});

test('formatStats uses the requested sentence', () => {
  assert.equal(
    formatStats({ found: 1234, total: 11037, ms: 87, bytes: 45678 }),
    'Retrieved 1,234 of 11,037 documents in 0.09 seconds (45.7 KB transferred)',
  );
});

test('runSearch rewrites the query, hydrates the top hits and measures', async () => {
  const seen = [];
  const results = [1, 2, 3].map((i) => ({ score: 1 / i, data: async () => ({ url: `/${i}.html`, excerpt: `<mark>x</mark> ${i}` }) }));
  const pf = { search: async (q) => (seen.push(q), { results }) };
  let clock = 100;
  const out = await runSearch({
    pf, text: 'The soup!', steps: BEST, stopwords: STOP, limit: 2,
    now: () => (clock += 50), bytesSince: (t0) => t0,
  });
  assert.deepEqual(seen, ['soup']);
  assert.equal(out.found, 3);
  assert.deepEqual(out.hits.map((h) => h.id), ['1', '2']);
  assert.equal(out.ms, 50);
  assert.equal(out.bytes, 150);
});

test('runSearch counts from `since` when the index was loaded by this search', async () => {
  const pf = { search: async () => ({ results: [] }) };
  const out = await runSearch({ pf, text: 'x', steps: [], since: 10, now: () => 110, bytesSince: (t0) => t0 });
  assert.equal(out.ms, 100);
  assert.equal(out.bytes, 10);
});
