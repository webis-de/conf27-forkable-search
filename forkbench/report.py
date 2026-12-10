"""Compare results across one or more run directories."""

import csv
import io
import statistics

from pathlib import Path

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


def gather(run_dirs, host=None, per_repetition=False):
    """Rows of every experiment in `run_dirs` (<host>/rep-<N> below each); repetitions are averaged unless asked not to."""
    rows = []
    for d in run_dirs:
        d = Path(d)
        for rep in sorted(p for p in d.glob("*/rep-*") if p.is_dir() and p.name[4:].isdigit()):
            if host and rep.parent.name != host:
                continue
            for row in collect_rows(RunStore(rep)):
                rows.append({"run": d.name, "host": rep.parent.name, "repetition": int(rep.name[4:]), **row})
    return rows if per_repetition else aggregate(rows)


def _numeric(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def aggregate(rows):
    """Mean over repetitions per (run, host, doc rep, query rep, config); `<column>_std` once there are several."""
    groups = {}
    for r in rows:
        groups.setdefault((r["run"], r["host"], r["doc_rep"], r["query_rep"], r["config"]), []).append(r)
    out = []
    for members in groups.values():
        row = {k: v for k, v in members[0].items() if k != "repetition"}
        row["repetitions"] = len(members)
        for key in members[0]:
            values = [m[key] for m in members if _numeric(m.get(key))]
            if key == "repetition" or not values or len(values) != len(members):
                continue
            row[key] = statistics.fmean(values)
            if len(values) > 1:
                row[f"{key}_std"] = statistics.stdev(values)
        out.append(row)
    return out


def pick_columns(rows, columns):
    if columns:
        return columns
    present = {k for r in rows for k in r}
    fixed = {"run", "host", "repetition", "repetitions", "doc_rep", "query_rep", "config", "index_time_ms", "index_size_bytes"}
    effectiveness = sorted(
        k for k in present
        if k not in fixed and "." not in k and not k.startswith("queries_") and not k.endswith("_std")
    )
    cols = ["run"]
    if len({r["host"] for r in rows}) > 1:
        cols.append("host")
    cols += ["doc_rep", "query_rep", "config"]
    if "repetition" in present:
        cols.append("repetition")
    elif any(r.get("repetitions", 1) > 1 for r in rows):
        cols.append("repetitions")
    cols += effectiveness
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
