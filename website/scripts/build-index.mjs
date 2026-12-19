// Builds a sharded inverted index: one JSON file per term prefix (2 chars).
// Clients fetch only the shards needed for a query.
import { readFileSync, writeFileSync, mkdirSync, rmSync } from 'node:fs';

const docs = JSON.parse(readFileSync('src/data/corpus.json', 'utf8'));
const tokenize = (s) => s.toLowerCase().match(/[a-z0-9]+/g) ?? [];

const shards = {};
for (const d of docs) {
  const tf = {};
  for (const t of tokenize(`${d.title} ${d.title} ${d.text}`)) tf[t] = (tf[t] || 0) + 1;
  for (const [t, n] of Object.entries(tf)) {
    const key = t.slice(0, 2);
    ((shards[key] ??= {})[t] ??= {})[d.id] = n;
  }
}

rmSync('public/index', { recursive: true, force: true });
mkdirSync('public/index', { recursive: true });
for (const [k, v] of Object.entries(shards)) writeFileSync(`public/index/${k}.json`, JSON.stringify(v));
writeFileSync('public/index/docs.json', JSON.stringify(docs));
writeFileSync('public/index/meta.json', JSON.stringify({ docs: docs.length, shards: Object.keys(shards).length }));
console.log(`index: ${docs.length} docs, ${Object.keys(shards).length} shards`);
