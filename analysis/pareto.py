"""Plot the Pareto frontiers (effectiveness vs. cost) of an experiment.

    python3 analysis/pareto.py experiments/data/trec-28-deep-learning-passages   # needs click and matplotlib, no Docker

Reads <experiment>/<host>/rep-*/summary.csv (written by `forkbench eval`), averages the repetitions and writes
pareto.png/pdf and pareto_frontier.csv (the runs on each frontier) to <experiment>/<host>/plots/.
Every point is one (document representation, query representation, ranking config) run; colour encodes the
document representation, the marker the query representation. The frontier (black line, bold points) connects
the runs for which no other run is both at least as effective and at most as expensive.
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
MARKERS = "osD^vP*X<>"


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


def draw(ax, rows, metric, cost, mode, colors, markers):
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
    for i, (x, y, r) in enumerate(pts):
        if i in on_front:
            continue
        ax.scatter(x, y, s=38, color=colors[r["doc_rep"]], marker=markers[r["query_rep"]],
                   edgecolor="white", linewidth=0.5, alpha=0.5, zorder=3)
    for i in front:
        x, y, r = pts[i]
        ax.scatter(x, y, s=95, color=colors[r["doc_rep"]], marker=markers[r["query_rep"]],
                   edgecolor="black", linewidth=1.3, zorder=5)

    fx = [xy[i][0] for i in front]
    fy = [xy[i][1] for i in front]
    xmax = max(x for x, _ in xy)
    ax.step(fx + [xmax], fy + [fy[-1]], where="post", color="black", linewidth=1.4, zorder=2)

    ax.set_xlabel(xlabel)
    ax.set_ylabel(METRICS.get(metric, metric))
    ax.grid(True, alpha=0.3, linewidth=0.6)
    ax.margins(x=0.12, y=0.12)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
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
@click.option("-o", "--output", type=click.Path(file_okay=False), help="Output directory [default: <experiment>/<host>/plots].")
def main(experiment, metrics, costs, mode, host, output):
    """Plot Pareto frontiers of the runs in EXPERIMENT (the mean over its repetitions)."""
    experiment = Path(experiment)
    host, repetitions, rows = read_experiment(experiment, host)
    metrics = metrics or ("ndcg_cut_10", "recip_rank")
    costs = costs or ("index-size", "transfer", "latency-p50")

    doc_reps = sorted({r["doc_rep"] for r in rows})
    query_reps = sorted({r["query_rep"] for r in rows})
    cmap = plt.get_cmap("tab10" if len(doc_reps) <= 10 else "tab20")
    colors = {d: cmap(i % cmap.N) for i, d in enumerate(doc_reps)}
    markers = {q: MARKERS[i % len(MARKERS)] for i, q in enumerate(query_reps)}

    plt.rcParams.update({"font.size": 10, "axes.titlesize": 11})
    fig, axes = plt.subplots(len(metrics), len(costs), figsize=(4.8 * len(costs), 4.0 * len(metrics) + 0.8),
                             squeeze=False)
    frontier = []
    for i, metric in enumerate(metrics):
        for j, cost in enumerate(costs):
            for x, y, r in draw(axes[i][j], rows, metric, cost, mode, colors, markers):
                frontier.append({"metric": metric, "cost": cost, "doc_rep": r["doc_rep"], "query_rep": r["query_rep"],
                                 "config": r["config"], "cost_value": x, "metric_value": y})

    handles = [Line2D([], [], marker="o", linestyle="", color=colors[d], label=d) for d in doc_reps]
    handles += [Line2D([], [], marker=markers[q], linestyle="", color="gray", label=q) for q in query_reps]
    handles.append(Line2D([], [], color="black", linewidth=1.4, label="Pareto frontier"))
    fig.legend(handles=handles[: len(doc_reps)], title="Document representation", loc="lower left",
               ncol=min(len(doc_reps), 4), frameon=False, bbox_to_anchor=(0.02, 0.0))
    fig.legend(handles=handles[len(doc_reps):], title="Query representation / frontier", loc="lower right",
               ncol=2, frameon=False, bbox_to_anchor=(0.98, 0.0))
    fig.suptitle(f"{experiment.name} on {host}: effectiveness vs. cost ({mode} mode, {repetitions} repetition{'s' * (repetitions > 1)})", fontsize=13)
    legend_rows = max(-(-len(doc_reps) // 4), -(-(len(query_reps) + 1) // 2))
    fig.tight_layout(rect=(0, 0.06 + 0.035 * legend_rows, 1, 0.97))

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
