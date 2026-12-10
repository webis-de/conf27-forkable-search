"""Plot the Pareto frontiers (effectiveness vs. cost) of an experiment.

    python3 analysis/pareto.py experiments/data/trec-28-deep-learning-passages   # needs click and matplotlib, no Docker

Reads <experiment>/<host>/rep-*/summary.csv (written by `forkbench eval`), averages the repetitions and writes
pareto.png/pdf and pareto_frontier.csv (the runs on each frontier) to <experiment>/<host>/plots/.
Every point is one (document representation, query representation, ranking config) run. The frontier (black
line) connects the runs for which no other run is both at least as effective and at most as expensive; those runs
are numbered; the key at the right gives their "<document representation> | <query representation>". All other
runs are grey.
"""

import csv
from pathlib import Path

import click
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

# name -> (column template, label, scale); {mode} is replaced with --mode
COSTS = {
    "index-size": ("index_size_bytes", "Index size [MB]", 1e-6),
    "transfer": ("{mode}.avg_kb", "Data transferred per query [KB]", 1.0),
    "latency-p50": ("{mode}.p50_ms", "Median query latency [ms]", 1.0),
    "latency-p95": ("{mode}.p95_ms", "95th percentile query latency [ms]", 1.0),
}
METRICS = {
    "map": "MAP",
    "ndcg": "nDCG",
    "ndcg_cut_10": "nDCG@10",
    "recall_100": "Recall@100",
    "recip_rank": "MRR",
}


def pareto_front(points):
    """Indices of the non-dominated points when maximising y and minimising x, ordered by increasing x."""
    front, best_y = [], float("-inf")
    for i in sorted(range(len(points)), key=lambda i: (points[i][0], -points[i][1])):
        if points[i][1] > best_y:
            front.append(i)
            best_y = points[i][1]
    return front


def read_rows(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def read_experiment(experiment, host=None):
    """Rows averaged over the repetitions of one host; returns (host, number of repetitions, rows)."""
    summaries = sorted(experiment.glob("*/rep-*/summary.csv"))
    hosts = sorted({s.parents[1].name for s in summaries})
    if host is None and len(hosts) > 1:
        raise click.ClickException(f"{experiment} has results from several hosts ({', '.join(hosts)}); choose one with --host")
    host = host or next(iter(hosts), None)
    summaries = [s for s in summaries if s.parents[1].name == host]
    if not summaries:
        raise click.ClickException(f"No <host>/rep-N/summary.csv in {experiment}; run `forkbench eval` first")
    groups = {}
    for s in summaries:
        for r in read_rows(s):
            groups.setdefault((r["doc_rep"], r["query_rep"], r["config"]), []).append(r)
    rows = []
    for members in groups.values():
        row = dict(members[0])
        for key in row:
            values = [number(m, key) for m in members]
            if key not in ("doc_rep", "query_rep", "config") and None not in values:
                row[key] = sum(values) / len(values)
        rows.append(row)
    return host, len(summaries), rows


def number(row, column):
    try:
        return float(row[column])
    except (KeyError, TypeError, ValueError):
        return None


def points(rows, metric, cost, mode):
    """(cost, effectiveness, row) for every run that has both numbers."""
    column, _, scale = COSTS[cost]
    column = column.format(mode=mode)
    pts = [(number(r, column), number(r, metric), r) for r in rows]
    return [(x * scale, y, r) for x, y, r in pts if x is not None and y is not None]


def draw(ax, pts, metric, cost, numbers):
    """Draw one panel; frontier runs carry the number of their (document, query) representation pair."""
    xy = [(x, y) for x, y, _ in pts]
    front = pareto_front(xy)
    on_front = set(front)
    others = [p for i, p in enumerate(xy) if i not in on_front]
    ax.scatter([x for x, _ in others], [y for _, y in others], s=30, color="#c9ced6", linewidth=0, zorder=3)
    fx, fy = [xy[i][0] for i in front], [xy[i][1] for i in front]
    ax.plot(fx, fy, color="#d62728", linewidth=1.4, zorder=4)
    for i in front:
        x, y, r = pts[i]
        n = numbers.get((r["doc_rep"], r["query_rep"]))
        ax.scatter([x], [y], s=210 if n else 40, color="#d62728", linewidth=0, zorder=5)
        if n:
            ax.annotate(str(n), (x, y), ha="center", va="center", color="white", fontsize=7, fontweight="bold", zorder=6)

    ax.set_xlabel(COSTS[cost][1])
    ax.set_ylabel(METRICS.get(metric, metric))
    ax.set_axisbelow(True)
    ax.grid(True, color="#e6e8ec", linewidth=0.8)
    ax.margins(x=0.08, y=0.1)
    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_visible(False)
    ax.tick_params(length=0, colors="#444444")
    return [pts[i] for i in front]


@click.command()
@click.argument("experiment", type=click.Path(exists=True, file_okay=False))
@click.option("-m", "--metric", "metrics", multiple=True, type=click.Choice(list(METRICS)),
              help="Effectiveness metric (one row each) [default: ndcg_cut_10, recip_rank].")
@click.option("-c", "--cost", "costs", multiple=True, type=click.Choice(list(COSTS)),
              help="Cost measure (one column each) [default: index-size, transfer, latency-p50].")
@click.option("--mode", type=click.Choice(["isolated", "cached"]), default="isolated", show_default=True,
              help="Which query mode the transfer and latency numbers come from.")
@click.option("--host", help="Host whose results are plotted [default: the only one].")
@click.option("--top", type=int, default=8, show_default=True,
              help="Number only the TOP (document, query) pairs found on most frontiers.")
@click.option("-o", "--output", type=click.Path(file_okay=False), help="Output directory [default: <experiment>/<host>/plots].")
def main(experiment, metrics, costs, mode, host, output, top):
    """Plot Pareto frontiers of the runs in EXPERIMENT (the mean over its repetitions)."""
    experiment = Path(experiment)
    host, repetitions, rows = read_experiment(experiment, host)
    metrics = metrics or ("ndcg_cut_10", "recip_rank")
    costs = costs or ("index-size", "transfer", "latency-p50")

    plt.rcParams.update({"font.size": 10, "font.family": "DejaVu Sans"})
    panels = {(m, c): points(rows, m, c, mode) for m in metrics for c in costs}
    fronts = {k: [pts[i] for i in pareto_front([(x, y) for x, y, _ in pts])] for k, pts in panels.items() if pts}
    # number the pairs that are on the most frontiers (ties: best first metric); the rest stay small unnumbered dots
    count, best = {}, {}
    for (metric, _), front in fronts.items():
        for _, y, r in front:
            key = (r["doc_rep"], r["query_rep"])
            count[key] = count.get(key, 0) + 1
            best[key] = max(best.get(key, 0), y if metric == metrics[0] else 0)
    ranked = sorted(count, key=lambda k: (-count[k], -best[k], k))
    numbers = {key: n for n, key in enumerate(ranked[:top], 1)}

    fig, axes = plt.subplots(len(metrics), len(costs), figsize=(4.4 * len(costs) + 3.9, 3.6 * len(metrics) + 0.8),
                             squeeze=False)
    frontier = []
    for i, metric in enumerate(metrics):
        for j, cost in enumerate(costs):
            ax = axes[i][j]
            if not panels[(metric, cost)]:
                ax.set_visible(False)
                continue
            for x, y, r in draw(ax, panels[(metric, cost)], metric, cost, numbers):
                frontier.append({"metric": metric, "cost": cost, "doc_rep": r["doc_rep"], "query_rep": r["query_rep"],
                                 "config": r["config"], "cost_value": x, "metric_value": y})

    key = "\n".join(f"{n:>2}  {d}  |  {q}" for (d, q), n in numbers.items())
    fig.suptitle(f"{experiment.name} on {host}: effectiveness vs. cost ({mode} mode, {repetitions} repetition{'s' * (repetitions > 1)})",
                 fontsize=12, x=0.02, ha="left")
    fig.tight_layout(rect=(0, 0, 1 - 3.7 / fig.get_figwidth(), 0.95))
    fig.text(1 - 3.6 / fig.get_figwidth(), 0.88, "Most frequent frontier runs\ndocuments  |  queries", fontsize=9,
             fontweight="bold", va="top")
    fig.text(1 - 3.6 / fig.get_figwidth(), 0.82, key, fontsize=8, va="top", family="DejaVu Sans Mono", linespacing=1.5)
    fig.text(1 - 3.6 / fig.get_figwidth(), 0.03, "small red: other frontier runs, grey: not on a frontier", fontsize=8, color="#888888")

    out = Path(output) if output else experiment / host / "plots"
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "pareto_frontier.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(frontier[0]) if frontier else ["metric"])
        writer.writeheader()
        writer.writerows(frontier)
    click.echo(f"wrote {out / 'pareto_frontier.csv'} (the runs on each frontier)")
    for ext in ("png", "pdf"):
        fig.savefig(out / f"pareto.{ext}", dpi=200)
        click.echo(f"wrote {out / f'pareto.{ext}'}")


if __name__ == "__main__":
    main()
