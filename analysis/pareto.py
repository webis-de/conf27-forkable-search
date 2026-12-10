"""Plot the Pareto frontiers (effectiveness vs. cost) of an experiment.

    python3 analysis/pareto.py experiments/data/trec-28-deep-learning-passages   # needs click and matplotlib, no Docker

Reads <experiment>/<host>/rep-*/summary.csv (written by `forkbench eval`), averages the repetitions and writes
pareto.png/pdf and pareto_frontier.csv (the runs on each frontier) to <experiment>/<host>/plots/.
Every point is one (document representation, query representation, ranking config) run. The frontier (black
line) connects the runs for which no other run is both at least as effective and at most as expensive; those runs
are labelled "<document representation> | <query representation>", all other runs are grey.
"""

import csv
from pathlib import Path

import click
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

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


def draw(ax, rows, metric, cost, mode):
    """Draw one panel; returns the frontier runs as (x, y, row) triples."""
    column, xlabel, scale = COSTS[cost]
    column = column.format(mode=mode)
    pts = [(number(r, column), number(r, metric), r) for r in rows]
    pts = [(x * scale, y, r) for x, y, r in pts if x is not None and y is not None]
    if not pts:
        ax.set_visible(False)
        return []
    xy = [(x, y) for x, y, _ in pts]

    front = pareto_front(xy)
    on_front = set(front)
    others = [p for i, p in enumerate(xy) if i not in on_front]
    ax.scatter([x for x, _ in others], [y for _, y in others], s=28, color="#bbbbbb", edgecolor="white",
               linewidth=0.5, zorder=3)
    fx = [xy[i][0] for i in front]
    fy = [xy[i][1] for i in front]
    xmax = max(x for x, _ in xy)
    ax.step(fx + [xmax], fy + [fy[-1]], where="post", color="black", linewidth=1.2, zorder=2)
    ax.scatter(fx, fy, s=55, color="#d62728", edgecolor="black", linewidth=0.8, zorder=5)

    ax.set_xlabel(xlabel)
    ax.set_ylabel(METRICS.get(metric, metric))
    ax.grid(True, alpha=0.3, linewidth=0.6)
    ax.margins(x=0.25, y=0.12)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    return [pts[i] for i in front]


OFFSETS = [(6, 5, "left"), (6, -11, "left"), (-6, 5, "right"), (-6, -11, "right"),
           (6, 17, "left"), (6, -23, "left"), (-6, 17, "right"), (-6, -23, "right")]


def place_labels(fig, ax, front):
    """Label the frontier runs, trying several offsets per label so that labels do not overlap."""
    renderer = fig.canvas.get_renderer()
    taken = []
    for x, y, r in front:
        best = None
        for dx, dy, ha in OFFSETS:
            text = ax.annotate(f"{r['doc_rep']} | {r['query_rep']}", (x, y), textcoords="offset points",
                               xytext=(dx, dy), ha=ha, fontsize=6.5, zorder=6,
                               bbox={"boxstyle": "square,pad=0.1", "fc": "white", "ec": "none", "alpha": 0.75})
            box = text.get_window_extent(renderer)
            if not any(box.overlaps(t) for t in taken):
                best = box
                break
            text.remove()
            best = best or None
        if best is None:  # no free spot: use the first offset anyway
            dx, dy, ha = OFFSETS[0]
            text = ax.annotate(f"{r['doc_rep']} | {r['query_rep']}", (x, y), textcoords="offset points",
                               xytext=(dx, dy), ha=ha, fontsize=6.5, zorder=6)
            best = text.get_window_extent(renderer)
        taken.append(best)


@click.command()
@click.argument("experiment", type=click.Path(exists=True, file_okay=False))
@click.option("-m", "--metric", "metrics", multiple=True, type=click.Choice(list(METRICS)),
              help="Effectiveness metric (one row each) [default: ndcg_cut_10, recip_rank].")
@click.option("-c", "--cost", "costs", multiple=True, type=click.Choice(list(COSTS)),
              help="Cost measure (one column each) [default: index-size, transfer, latency-p50].")
@click.option("--mode", type=click.Choice(["isolated", "cached"]), default="isolated", show_default=True,
              help="Which query mode the transfer and latency numbers come from.")
@click.option("--host", help="Host whose results are plotted [default: the only one].")
@click.option("-o", "--output", type=click.Path(file_okay=False), help="Output directory [default: <experiment>/<host>/plots].")
def main(experiment, metrics, costs, mode, host, output):
    """Plot Pareto frontiers of the runs in EXPERIMENT (the mean over its repetitions)."""
    experiment = Path(experiment)
    host, repetitions, rows = read_experiment(experiment, host)
    metrics = metrics or ("ndcg_cut_10", "recip_rank")
    costs = costs or ("index-size", "transfer", "latency-p50")

    plt.rcParams.update({"font.size": 10, "axes.titlesize": 11})
    fig, axes = plt.subplots(len(metrics), len(costs), figsize=(5.6 * len(costs), 4.2 * len(metrics) + 0.6),
                             squeeze=False)
    frontier, panels = [], []
    for i, metric in enumerate(metrics):
        for j, cost in enumerate(costs):
            panel = draw(axes[i][j], rows, metric, cost, mode)
            panels.append((axes[i][j], panel))
            for x, y, r in panel:
                frontier.append({"metric": metric, "cost": cost, "doc_rep": r["doc_rep"], "query_rep": r["query_rep"],
                                 "config": r["config"], "cost_value": x, "metric_value": y})

    handles = [
        Line2D([], [], marker="o", linestyle="-", color="black", markerfacecolor="#d62728", label="Pareto frontier"),
        Line2D([], [], marker="o", linestyle="", color="#bbbbbb", label="other runs"),
    ]
    fig.legend(handles=handles, loc="lower center", ncol=2, frameon=False)
    fig.suptitle(f"{experiment.name} on {host}: effectiveness vs. cost ({mode} mode, {repetitions} repetition{'s' * (repetitions > 1)})", fontsize=13)
    fig.tight_layout(rect=(0, 0.04, 1, 0.97))
    for ax, panel in panels:
        place_labels(fig, ax, panel)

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
