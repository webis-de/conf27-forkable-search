"""Compare results across one or more run directories."""

import csv
import io

from .evaluation import collect_rows
from .runstore import RunStore

DEFAULT_COLUMNS = [
    "run",
    "doc_rep",
    "query_rep",
    "config",
    "queries_with_results",
    "queries_judged",
    "isolated.p50_ms",
    "isolated.p95_ms",
    "cached.qps",
    "isolated.avg_kb",
    "index_time_ms",
    "index_size_bytes",
]


def gather(run_dirs):
    rows = []
    for d in run_dirs:
        store = RunStore(d)
        for row in collect_rows(store):
            rows.append({"run": store.root.name, **row})
    return rows


def pick_columns(rows, columns):
    if columns:
        return columns
    present = {k for r in rows for k in r}
    fixed = {"run", "doc_rep", "query_rep", "config", "index_time_ms", "index_size_bytes"}
    effectiveness = sorted(
        k for k in present
        if k not in fixed and "." not in k and not k.startswith("queries_")
    )
    cols = ["run", "doc_rep", "query_rep", "config"] + effectiveness
    cols += [c for c in DEFAULT_COLUMNS[4:] if c in present and c not in cols]
    return cols


def _fmt(value):
    if isinstance(value, float):
        return f"{value:.4f}" if abs(value) < 100 else f"{value:.1f}"
    return "" if value is None else str(value)


def render(rows, columns, fmt):
    cells = [[_fmt(r.get(c)) for c in columns] for r in rows]
    if fmt == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(columns)
        w.writerows(cells)
        return buf.getvalue()
    if fmt == "md":
        lines = ["| " + " | ".join(columns) + " |", "|" + "|".join("---" for _ in columns) + "|"]
        lines += ["| " + " | ".join(row) + " |" for row in cells]
        return "\n".join(lines) + "\n"
    widths = [max([len(c)] + [len(row[i]) for row in cells]) for i, c in enumerate(columns)]
    line = lambda row: "  ".join(v.ljust(w) for v, w in zip(row, widths)).rstrip()
    return "\n".join([line(columns), line(["-" * w for w in widths])] + [line(r) for r in cells]) + "\n"
