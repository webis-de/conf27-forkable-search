// Pagefind stores one file per document (and per index chunk): ~10,000 files per index. The build packs them
// into <index>/pagefind.pack (see scripts/build-indexes.py); this fetch wrapper serves the requests for the
// original files with range requests into the pack, so Pagefind itself runs unchanged.

const PACKED = /^(.*\/)pagefind\/((?:fragment|index)\/[^/?#]+)/;

/** Wraps `fetch`: requests for packed Pagefind files become range requests into pagefind.pack. */
export function packedFetch(fetchImpl) {
  const tables = new Map();
  const table = (base) => {
    if (!tables.has(base)) {
      tables.set(base, fetchImpl(`${base}pack.json`).then((r) => r.json()).then(({ files, sizes }) => {
        const entries = new Map();
        let offset = 0;
        files.forEach((f, i) => { entries.set(f, [offset, sizes[i]]); offset += sizes[i]; });
        return entries;
      }));
    }
    return tables.get(base);
  };
  return async (input, init) => {
    const url = typeof input === 'string' ? input : input.url ?? String(input);
    const m = PACKED.exec(url);
    if (!m) return fetchImpl(input, init);
    const [, base, path] = m;
    const entry = (await table(base)).get(path);
    if (!entry) return new Response(null, { status: 404 });
    const [offset, size] = entry;
    const response = await fetchImpl(`${base}pagefind.pack`, { headers: { Range: `bytes=${offset}-${offset + size - 1}` } });
    if (!response.ok) return response;
    const bytes = await response.arrayBuffer();
    // a server that ignores Range answers with the whole pack
    return new Response(response.status === 206 ? bytes : bytes.slice(offset, offset + size));
  };
}
