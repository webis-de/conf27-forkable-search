import asyncio
import os
import time
import json
from itertools import product
from statistics import median

import ir_datasets
from playwright.async_api import async_playwright

BASE_URL = "http://localhost:3000"
OUTPUT_DIR = "/output"
DATASET = os.getenv("DATASET", "unknown")
IR_DATASET = os.getenv("IR_DATASET", DATASET)

PARAM_GRID = {
    "termFrequency": [0.4],
    "pageLength": [0.85],
    "termSimilarity": [2.0],
    "termSaturation": [0.8],
}

def get_output_path():
    path = os.path.join(OUTPUT_DIR, DATASET)
    os.makedirs(path, exist_ok=True)
    return path

def get_query_text(q):
    for field in ("text", "title", "query", "description", "all"):
        value = getattr(q, field, None)
        if value:
            return value
    raise ValueError(
        f"Could not find a usable query text field for query type {type(q).__name__}"
    )

def load_queries(dataset_name):
    dataset = ir_datasets.load(dataset_name)
    return [(str(q.query_id), get_query_text(q)) for q in dataset.queries_iter()]

def generate_configs(grid):
    keys = grid.keys()
    for values in product(*grid.values()):
        yield dict(zip(keys, values))

def config_name(config):
    return "PREPROCESSED_" + "_".join(f"{k}-{v}" for k, v in config.items())

def percentile(values, p):
    if not values:
        return 0.0
    values = sorted(values)
    idx = int((len(values) - 1) * p)
    return values[idx]

class SimplePagefindBytesTracker:
    def __init__(self):
        self.enabled = False
        self.current_bytes = 0

    def _is_pagefind_request(self, url: str) -> bool:
        return "/pagefind/" in url

    async def handle_response(self, response):
        if not self.enabled:
            return

        if not self._is_pagefind_request(response.url):
            return

        try:
            headers = await response.all_headers()
            content_length = headers.get("content-length")
            if content_length is not None:
                self.current_bytes += int(content_length)
        except Exception:
            pass

    def start(self):
        self.current_bytes = 0
        self.enabled = True

    def stop(self):
        self.enabled = False

    def get_bytes(self):
        return self.current_bytes

async def init_pagefind(page):
    await page.evaluate(
        """async () => {
            window.pagefind = await import('/pagefind/pagefind.js')
            await window.pagefind.init()
        }"""
    )

async def set_pagefind_ranking(page, ranking):
    await page.evaluate(
        """async (ranking) => {
            await window.pagefind.options({ ranking })
        }""",
        ranking,
    )

async def search_pagefind_only(page, query):
    return await page.evaluate(
        """async (query) => {
            const search = await window.pagefind.search(query)
            window.__last_pagefind_results = search.results

            return search.results.map(r => ({
                score: r.score
            }))
        }""",
        query,
    )

async def hydrate_last_results(page):
    return await page.evaluate(
        """async () => {
            const results = window.__last_pagefind_results || []
            const output = []

            for (const r of results) {
                const data = await r.data()
                output.push({
                    url: data.url,
                    score: r.score
                })
            }

            return output
        }"""
    )

async def make_page_with_tracker(browser):
    page = await browser.new_page()
    tracker = SimplePagefindBytesTracker()

    page.on(
        "response",
        lambda response: asyncio.create_task(tracker.handle_response(response))
    )

    return page, tracker

async def measure_page_start_bytes(browser):
    page, tracker = await make_page_with_tracker(browser)

    last_error = None
    for _ in range(10):
        try:
            tracker.start()
            await page.goto(BASE_URL, wait_until="load", timeout=10000)
            await init_pagefind(page)
            await asyncio.sleep(0.1)
            tracker.stop()

            page_start_bytes = tracker.get_bytes()
            await page.close()
            return page_start_bytes
        except Exception as e:
            last_error = e
            await asyncio.sleep(1)

    await page.close()
    raise last_error

async def run_single_isolated_query(browser, query, ranking):
    page, tracker = await make_page_with_tracker(browser)

    last_error = None
    for _ in range(10):
        try:
            await page.goto(BASE_URL, wait_until="load", timeout=10000)
            await init_pagefind(page)
            await set_pagefind_ranking(page, ranking)

            tracker.start()
            search_start = time.perf_counter()
            await search_pagefind_only(page, query)
            search_end = time.perf_counter()
            await asyncio.sleep(0.05)
            tracker.stop()

            search_phase_bytes = tracker.get_bytes()
            search_phase_latency_ms = (search_end - search_start) * 1000.0

            tracker.start()
            hydrate_start = time.perf_counter()
            results = await hydrate_last_results(page)
            hydrate_end = time.perf_counter()
            await asyncio.sleep(0.05)
            tracker.stop()

            result_data_bytes = tracker.get_bytes()
            result_data_latency_ms = (hydrate_end - hydrate_start) * 1000.0

            total_query_bytes = search_phase_bytes + result_data_bytes
            total_query_latency_ms = (
                search_phase_latency_ms + result_data_latency_ms
            )

            await page.close()

            return {
                "search_phase_bytes": search_phase_bytes,
                "result_data_bytes": result_data_bytes,
                "total_query_bytes": total_query_bytes,
                "search_phase_latency_ms": search_phase_latency_ms,
                "result_data_latency_ms": result_data_latency_ms,
                "total_query_latency_ms": total_query_latency_ms,
                "results": results,
            }

        except Exception as e:
            last_error = e
            await asyncio.sleep(1)

    await page.close()
    raise last_error

async def run_cached_query_session(browser, query_items, ranking):
    """
    Einmal page start, dann alle Queries nacheinander auf derselben Seite.
    Damit kann Pagefind-internes Caching wirken.
    """
    page, tracker = await make_page_with_tracker(browser)

    last_error = None
    for _ in range(10):
        try:
            await page.goto(BASE_URL, wait_until="load", timeout=10000)
            await init_pagefind(page)
            await set_pagefind_ranking(page, ranking)

            measurements = []

            for qid, query in query_items:
                tracker.start()
                search_start = time.perf_counter()
                await search_pagefind_only(page, query)
                search_end = time.perf_counter()
                await asyncio.sleep(0.05)
                tracker.stop()

                search_phase_bytes = tracker.get_bytes()
                search_phase_latency_ms = (search_end - search_start) * 1000.0

                tracker.start()
                hydrate_start = time.perf_counter()
                results = await hydrate_last_results(page)
                hydrate_end = time.perf_counter()
                await asyncio.sleep(0.05)
                tracker.stop()

                result_data_bytes = tracker.get_bytes()
                result_data_latency_ms = (hydrate_end - hydrate_start) * 1000.0

                total_query_bytes = search_phase_bytes + result_data_bytes
                total_query_latency_ms = (
                    search_phase_latency_ms + result_data_latency_ms
                )

                measurements.append({
                    "qid": qid,
                    "query": query,
                    "search_phase_bytes": search_phase_bytes,
                    "result_data_bytes": result_data_bytes,
                    "total_query_bytes": total_query_bytes,
                    "search_phase_latency_ms": search_phase_latency_ms,
                    "result_data_latency_ms": result_data_latency_ms,
                    "total_query_latency_ms": total_query_latency_ms,
                    "results": results,
                })

            await page.close()
            return measurements

        except Exception as e:
            last_error = e
            await asyncio.sleep(1)

    await page.close()
    raise last_error

def build_metrics_block(
    dataset,
    ir_dataset,
    config_name_value,
    ranking,
    page_start_bytes,
    total_time_s,
    total_results,
    per_query_measurements,
):
    query_count = len(per_query_measurements)
    throughput_qps = query_count / total_time_s if total_time_s > 0 else 0.0

    search_phase_latencies_ms = [
        m["search_phase_latency_ms"] for m in per_query_measurements
    ]
    result_data_latencies_ms = [
        m["result_data_latency_ms"] for m in per_query_measurements
    ]
    total_query_latencies_ms = [
        m["total_query_latency_ms"] for m in per_query_measurements
    ]

    per_query_search_phase_bytes = {
        m["qid"]: m["search_phase_bytes"] for m in per_query_measurements
    }
    per_query_result_data_bytes = {
        m["qid"]: m["result_data_bytes"] for m in per_query_measurements
    }
    per_query_total_query_bytes = {
        m["qid"]: m["total_query_bytes"] for m in per_query_measurements
    }
    per_query_total_session_bytes = {
        m["qid"]: page_start_bytes + m["total_query_bytes"] for m in per_query_measurements
    }

    search_bytes_values = list(per_query_search_phase_bytes.values())
    result_bytes_values = list(per_query_result_data_bytes.values())
    total_query_bytes_values = list(per_query_total_query_bytes.values())
    total_session_bytes_values = list(per_query_total_session_bytes.values())

    return {
        "dataset": dataset,
        "ir_dataset": ir_dataset,
        "config_name": config_name_value,
        "ranking": ranking,
        "query_count": query_count,
        "total_results": total_results,
        "total_time_s": total_time_s,
        "throughput_qps": throughput_qps,
        "page_start": {
            "bytes_loaded": page_start_bytes,
        },
        "queries": {
            "search_phase": {
                "avg_latency_ms": (
                    sum(search_phase_latencies_ms) / len(search_phase_latencies_ms)
                    if search_phase_latencies_ms else 0.0
                ),
                "p50_latency_ms": (
                    median(search_phase_latencies_ms)
                    if search_phase_latencies_ms else 0.0
                ),
                "p95_latency_ms": percentile(search_phase_latencies_ms, 0.95),
                "p99_latency_ms": percentile(search_phase_latencies_ms, 0.99),
                "avg_bytes": (
                    sum(search_bytes_values) / len(search_bytes_values)
                    if search_bytes_values else 0.0
                ),
                "p50_bytes": percentile(search_bytes_values, 0.50),
                "p95_bytes": percentile(search_bytes_values, 0.95),
                "p99_bytes": percentile(search_bytes_values, 0.99),
                "per_query_bytes": per_query_search_phase_bytes,
            },
            "result_data": {
                "avg_latency_ms": (
                    sum(result_data_latencies_ms) / len(result_data_latencies_ms)
                    if result_data_latencies_ms else 0.0
                ),
                "p50_latency_ms": (
                    median(result_data_latencies_ms)
                    if result_data_latencies_ms else 0.0
                ),
                "p95_latency_ms": percentile(result_data_latencies_ms, 0.95),
                "p99_latency_ms": percentile(result_data_latencies_ms, 0.99),
                "avg_bytes": (
                    sum(result_bytes_values) / len(result_bytes_values)
                    if result_bytes_values else 0.0
                ),
                "p50_bytes": percentile(result_bytes_values, 0.50),
                "p95_bytes": percentile(result_bytes_values, 0.95),
                "p99_bytes": percentile(result_bytes_values, 0.99),
                "per_query_bytes": per_query_result_data_bytes,
            },
            "total_query": {
                "avg_latency_ms": (
                    sum(total_query_latencies_ms) / len(total_query_latencies_ms)
                    if total_query_latencies_ms else 0.0
                ),
                "p50_latency_ms": (
                    median(total_query_latencies_ms)
                    if total_query_latencies_ms else 0.0
                ),
                "p95_latency_ms": percentile(total_query_latencies_ms, 0.95),
                "p99_latency_ms": percentile(total_query_latencies_ms, 0.99),
                "avg_bytes": (
                    sum(total_query_bytes_values) / len(total_query_bytes_values)
                    if total_query_bytes_values else 0.0
                ),
                "p50_bytes": percentile(total_query_bytes_values, 0.50),
                "p95_bytes": percentile(total_query_bytes_values, 0.95),
                "p99_bytes": percentile(total_query_bytes_values, 0.99),
                "per_query_bytes": per_query_total_query_bytes,
            },
            "total_session": {
                "avg_bytes": (
                    sum(total_session_bytes_values) / len(total_session_bytes_values)
                    if total_session_bytes_values else 0.0
                ),
                "p50_bytes": percentile(total_session_bytes_values, 0.50),
                "p95_bytes": percentile(total_session_bytes_values, 0.95),
                "p99_bytes": percentile(total_session_bytes_values, 0.99),
                "per_query_bytes": per_query_total_session_bytes,
            },
        },
    }

async def run_queries():
    query_items = load_queries(IR_DATASET)
    output_path = get_output_path()

    async with async_playwright() as p:
        browser = await p.chromium.launch()

        for config in generate_configs(PARAM_GRID):
            name = config_name(config)

            run_path = os.path.join(output_path, f"run_{name}.txt")
            metrics_path = os.path.join(output_path, f"metrics_{name}.json")

            print(f"Writing: {run_path}")
            print(f"Writing: {metrics_path}")

            isolated_start = time.perf_counter()
            isolated_page_start_bytes = await measure_page_start_bytes(browser)

            isolated_measurements = []

            with open(run_path, "w", encoding="utf-8") as run_file:
                for qid, query in query_items:
                    measurement = await run_single_isolated_query(
                        browser, query, config
                    )
                    measurement["qid"] = qid
                    measurement["query"] = query
                    isolated_measurements.append(measurement)

                    for rank, r in enumerate(measurement["results"], start=1):
                        docid = r["url"].split("/")[-1].replace(".html", "")
                        score = r["score"]
                        run_file.write(f"{qid} Q0 {docid} {rank} {score} pagefind\n")

            isolated_end = time.perf_counter()
            isolated_total_time_s = isolated_end - isolated_start
            isolated_total_results = sum(
                len(m["results"]) for m in isolated_measurements
            )

            isolated_metrics = build_metrics_block(
                dataset=DATASET,
                ir_dataset=IR_DATASET,
                config_name_value=name,
                ranking=config,
                page_start_bytes=isolated_page_start_bytes,
                total_time_s=isolated_total_time_s,
                total_results=isolated_total_results,
                per_query_measurements=isolated_measurements,
            )

            cached_start = time.perf_counter()
            cached_page_start_bytes = await measure_page_start_bytes(browser)

            cached_measurements = await run_cached_query_session(
                browser,
                query_items,
                config
            )

            cached_end = time.perf_counter()
            cached_total_time_s = cached_end - cached_start
            cached_total_results = sum(
                len(m["results"]) for m in cached_measurements
            )

            cached_metrics = build_metrics_block(
                dataset=DATASET,
                ir_dataset=IR_DATASET,
                config_name_value=name,
                ranking=config,
                page_start_bytes=cached_page_start_bytes,
                total_time_s=cached_total_time_s,
                total_results=cached_total_results,
                per_query_measurements=cached_measurements,
            )

            metrics = {
                "dataset": DATASET,
                "ir_dataset": IR_DATASET,
                "config_name": name,
                "ranking": config,
                "isolated": isolated_metrics,
                "cached_benchmark": cached_metrics,
            }

            with open(metrics_path, "w", encoding="utf-8") as f:
                json.dump(metrics, f, indent=2)

            print(
                f"{name} | isolated: "
                f"{isolated_metrics['query_count']} queries in {isolated_metrics['total_time_s']:.3f}s "
                f"-> {isolated_metrics['throughput_qps']:.3f} q/s | "
                f"avg_total_query_bytes={isolated_metrics['queries']['total_query']['avg_bytes']:.1f}"
            )

            print(
                f"{name} | cached: "
                f"{cached_metrics['query_count']} queries in {cached_metrics['total_time_s']:.3f}s "
                f"-> {cached_metrics['throughput_qps']:.3f} q/s | "
                f"avg_total_query_bytes={cached_metrics['queries']['total_query']['avg_bytes']:.1f}"
            )

        await browser.close()

asyncio.run(run_queries())