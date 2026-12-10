"""Run queries against a built Pagefind index in headless Chromium."""

import asyncio
import functools
import http.server
import threading
import time
from contextlib import contextmanager
from statistics import mean, median

from .datasets import doc_id_from_url
from .strategies import make_rewriter


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@contextmanager
def serve(directory):
    """Serve a directory on a free local port; yields the base URL."""
    handler = functools.partial(_QuietHandler, directory=str(directory))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


def percentile(values, p):
    if not values:
        return 0.0
    values = sorted(values)
    return values[int((len(values) - 1) * p)]


def summarize(values):
    return {
        "avg": mean(values) if values else 0.0,
        "p50": median(values) if values else 0.0,
        "p95": percentile(values, 0.95),
        "p99": percentile(values, 0.99),
    }


class BytesTracker:
    """Sums content-length of /pagefind/ responses while enabled."""

    def __init__(self):
        self.enabled = False
        self.bytes = 0

    async def on_response(self, response):
        if not self.enabled or "/pagefind/" not in response.url:
            return
        try:
            length = (await response.all_headers()).get("content-length")
            if length is not None:
                self.bytes += int(length)
        except Exception:
            pass

    def start(self):
        self.bytes, self.enabled = 0, True

    def stop(self):
        self.enabled = False
        return self.bytes


async def _new_page(browser):
    page = await browser.new_page()
    tracker = BytesTracker()
    page.on("response", lambda r: asyncio.create_task(tracker.on_response(r)))
    return page, tracker


async def _open(page, base_url, ranking):
    await page.goto(base_url, wait_until="load", timeout=10000)
    await page.evaluate(
        """async () => {
            window.pagefind = await import('/pagefind/pagefind.js')
            await window.pagefind.init()
        }"""
    )
    if ranking:
        await page.evaluate("(ranking) => window.pagefind.options({ ranking })", ranking)


async def _search(page, query):
    await page.evaluate(
        """async (q) => {
            const s = await window.pagefind.search(q)
            window.__results = s.results
        }""",
        query,
    )


async def _hydrate(page, top_k):
    return await page.evaluate(
        """async (k) => {
            const rs = (window.__results || []).slice(0, k ?? undefined)
            const out = []
            for (const r of rs) {
                const d = await r.data()
                out.push({ url: d.url, score: r.score })
            }
            return out
        }""",
        top_k,
    )


async def _measure(page, tracker, qid, query, search_query, top_k, settle):
    tracker.start()
    t0 = time.perf_counter()
    await _search(page, search_query)
    t1 = time.perf_counter()
    await asyncio.sleep(settle)
    search_bytes = tracker.stop()

    tracker.start()
    t2 = time.perf_counter()
    results = await _hydrate(page, top_k)
    t3 = time.perf_counter()
    await asyncio.sleep(settle)
    data_bytes = tracker.stop()

    return {
        "qid": qid,
        "query": query,
        "search_query": search_query,
        "search_ms": (t1 - t0) * 1000,
        "data_ms": (t3 - t2) * 1000,
        "total_ms": (t1 - t0 + t3 - t2) * 1000,
        "search_bytes": search_bytes,
        "data_bytes": data_bytes,
        "total_bytes": search_bytes + data_bytes,
        "results": results,
    }


async def _retry(fn, attempts=3):
    last = None
    for _ in range(attempts):
        try:
            return await fn()
        except Exception as e:
            last = e
            await asyncio.sleep(1)
    raise last


async def _page_start_bytes(browser, base_url, ranking):
    page, tracker = await _new_page(browser)
    try:
        tracker.start()
        await _retry(lambda: _open(page, base_url, ranking))
        await asyncio.sleep(0.1)
        return tracker.stop()
    finally:
        await page.close()


async def _isolated(browser, base_url, queries, ranking, top_k, settle, progress):
    out = []
    for qid, query, search_query in queries:
        async def one():
            page, tracker = await _new_page(browser)
            try:
                await _open(page, base_url, ranking)
                return await _measure(page, tracker, qid, query, search_query, top_k, settle)
            finally:
                await page.close()

        out.append(await _retry(one))
        progress()
    return out


async def _cached(browser, base_url, queries, ranking, top_k, settle, progress):
    page, tracker = await _new_page(browser)
    try:
        await _retry(lambda: _open(page, base_url, ranking))
        out = []
        for qid, query, search_query in queries:
            out.append(await _measure(page, tracker, qid, query, search_query, top_k, settle))
            progress()
        return out
    finally:
        await page.close()


def build_metrics(mode, ranking, page_start_bytes, total_time_s, measurements):
    n = len(measurements)

    def col(key):
        return [m[key] for m in measurements]

    return {
        "mode": mode,
        "ranking": ranking,
        "query_count": n,
        "total_results": sum(len(m["results"]) for m in measurements),
        "empty_queries": sum(1 for m in measurements if not m["results"]),
        "total_time_s": total_time_s,
        "throughput_qps": n / total_time_s if total_time_s > 0 else 0.0,
        "page_start_bytes": page_start_bytes,
        "latency_ms": {
            "search": summarize(col("search_ms")),
            "result_data": summarize(col("data_ms")),
            "total": summarize(col("total_ms")),
        },
        "bytes": {
            "search": summarize(col("search_bytes")),
            "result_data": summarize(col("data_bytes")),
            "total": summarize(col("total_bytes")),
        },
        "per_query": [
            {
                "qid": m["qid"],
                "search_query": m["search_query"],
                "n_results": len(m["results"]),
                "total_ms": m["total_ms"],
                "total_bytes": m["total_bytes"],
            }
            for m in measurements
        ],
    }


def write_run(path, measurements):
    with open(path, "w", encoding="utf-8") as f:
        for m in measurements:
            for rank, r in enumerate(m["results"], start=1):
                f.write(f"{m['qid']} Q0 {doc_id_from_url(r['url'])} {rank} {r['score']} pagefind\n")


async def run_config(browser, base_url, queries, ranking, cfg, progress):
    """Run one ranking config in all configured modes; returns (metrics, run_measurements)."""
    qcfg = cfg["query"]
    rewrite = make_rewriter(qcfg)
    queries = [(qid, text, rewrite(text)) for qid, text in queries]
    runner = {"isolated": _isolated, "cached": _cached}
    metrics, first = {}, None
    for mode in qcfg["modes"]:
        t0 = time.perf_counter()
        start_bytes = await _page_start_bytes(browser, base_url, ranking)
        measurements = await runner[mode](
            browser, base_url, queries, ranking, qcfg["top_k"], qcfg["settle_s"], progress
        )
        elapsed = time.perf_counter() - t0
        metrics[mode] = build_metrics(mode, ranking, start_bytes, elapsed, measurements)
        first = first if first is not None else measurements
    return metrics, first


async def run_all(site_dir, queries, rankings, cfg, on_config, progress):
    """`on_config(ranking, metrics, run_measurements)` is called after each config."""
    from playwright.async_api import async_playwright

    with serve(site_dir) as base_url:
        async with async_playwright() as p:
            browser = await p.chromium.launch()
            try:
                for ranking in rankings:
                    metrics, first = await run_config(
                        browser, base_url, queries, ranking, cfg, progress
                    )
                    on_config(ranking, metrics, first)
            finally:
                await browser.close()
