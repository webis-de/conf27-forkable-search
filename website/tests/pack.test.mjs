import { test } from 'node:test';
import assert from 'node:assert/strict';
import { packedFetch } from '../src/lib/pack.js';

const PACK = new TextEncoder().encode('AAABBCCCC'); // a.pf_fragment, b.pf_fragment, c.pf_index
const TABLE = { files: ['fragment/a.pf_fragment', 'fragment/b.pf_fragment', 'index/c.pf_index'], sizes: [3, 2, 4] };
const BASE = 'http://h/indexes/r/raw/';

function fakeFetch({ ranges = true } = {}) {
  const calls = [];
  const impl = async (url, init) => {
    calls.push([url, init?.headers?.Range]);
    if (url === `${BASE}pack.json`) return new Response(JSON.stringify(TABLE));
    if (url === `${BASE}pagefind.pack`) {
      const m = /bytes=(\d+)-(\d+)/.exec(init?.headers?.Range ?? '');
      return ranges && m ? new Response(PACK.slice(+m[1], +m[2] + 1), { status: 206 }) : new Response(PACK);
    }
    return new Response('plain');
  };
  return { impl, calls };
}
const text = async (r) => new TextDecoder().decode(await r.arrayBuffer());

test('packed files are served with range requests into the pack', async () => {
  const { impl, calls } = fakeFetch();
  const f = packedFetch(impl);
  assert.equal(await text(await f(`${BASE}pagefind/fragment/b.pf_fragment`)), 'BB');
  assert.equal(await text(await f(`${BASE}pagefind/index/c.pf_index?ts=1`)), 'CCCC');
  assert.equal(await text(await f(`${BASE}pagefind/fragment/a.pf_fragment`)), 'AAA');
  assert.deepEqual(calls.filter(([u]) => u.endsWith('pack')).map(([, r]) => r), ['bytes=3-4', 'bytes=5-8', 'bytes=0-2']);
  assert.equal(calls.filter(([u]) => u.endsWith('pack.json')).length, 1, 'the table is fetched once');
});

test('a server without range support still yields the right bytes', async () => {
  const { impl, calls } = fakeFetch({ ranges: false });
  const f = packedFetch(impl);
  assert.equal(await text(await f(`${BASE}pagefind/fragment/b.pf_fragment`)), 'BB');
  assert.equal(await text(await f(`${BASE}pagefind/fragment/a.pf_fragment`)), 'AAA');
  assert.equal(calls.filter(([u]) => u.endsWith('pack')).length, 1, 'the whole pack is downloaded once');
});

test('other requests pass through and unknown files are 404', async () => {
  const f = packedFetch(fakeFetch().impl);
  assert.equal(await text(await f(`${BASE}pagefind/pagefind-entry.json`)), 'plain');
  assert.equal((await f(`${BASE}pagefind/fragment/zzz.pf_fragment`)).status, 404);
});
