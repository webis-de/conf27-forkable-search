"""Plot the Pareto frontiers (effectiveness vs. cost) of an experiment.

    python3 analysis/pareto.py experiments/data/trec-28-deep-learning-passages   # needs click and matplotlib, no Docker

Reads <experiment>/<host>/rep-*/summary.csv (written by `forkbench eval`), averages the repetitions and writes
pareto.png/pdf and pareto_frontier.csv (the runs on each frontier) to <experiment>/<host>/plots/.
Every point is one (document representation, query representation, ranking config) run. The frontier (grey
line) connects the runs for which no other run is both at least as effective and at most as expensive. Frontier
runs show the document representation as colour (a range: how many terms are kept) and fill (filled: stopwords removed) and
the query representation as marker shape. All other runs are grey.
"""

import csv
import math
import re
from pathlib import Path

import click
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

# name -> (column template, label, scale); {mode} is replaced with --mode
COSTS = {
    "index-size": ("index_size_bytes", "Index size [MB]", 1e-6),
    "transfer": ("{mode}.avg_kb", "Traffic [MB/Query]", 1e-3),
    "latency-p50": ("{mode}.p50_ms", "Latency [s]", 1e-3),
    "latency-p95": ("{mode}.p95_ms", "95th percentile latency [s]", 1e-3),
}
DATASET_NAMES = {"trec-18-web": "ClueWeb09", "trec-22-web": "ClueWeb12", "trec-28-deep-learning-passages": "MS MARCO",
                 "trec-33-rag": "TREC RAG", "trec-robust-2004-fold-1": "Robust04"}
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


def frontier_record(r, mode):
    """Every metric and cost of a run, for the frontier csv files."""
    out = {m: number(r, m) for m in METRICS}
    for name, (column, _, scale) in COSTS.items():
        value = number(r, column.format(mode=mode))
        out[name] = None if value is None else value * scale
    return out


def doc_style(doc_rep):
    """(truncation length or None, stopwords removed) of a document representation name like nostop-first50."""
    m = re.search(r"first(\d+)", doc_rep)
    return (int(m.group(1)) if m else None), "nostop" in doc_rep


def draw(ax, pts, metric, cost, colors, markers):
    """Draw one panel: grey runs, the frontier line, and frontier runs as coloured (documents) shapes (queries)."""
    xy = [(x, y) for x, y, _ in pts]
    front = pareto_front(xy)
    on_front = set(front)
    others = [p for i, p in enumerate(xy) if i not in on_front]
    ax.scatter([x for x, _ in others], [y for _, y in others], s=30, color="#c9ced6", linewidth=0, zorder=3, clip_on=False)
    ax.plot([xy[i][0] for i in front], [xy[i][1] for i in front], color="#999999", linewidth=1.0, zorder=4, clip_on=False)
    for i in front:
        x, y, r = pts[i]
        length, nostop = doc_style(r["doc_rep"])
        color = colors[length]
        ax.scatter([x], [y], s=90, marker=markers[r["query_rep"]], zorder=5, linewidth=1.6,
                   facecolor=color if nostop else "white", edgecolor=color, clip_on=False)
    ax.set_xlabel(COSTS[cost][1])
    ax.set_ylabel(METRICS.get(metric, metric))
    ax.set_axisbelow(True)
    ax.grid(True, color="#e6e8ec", linewidth=0.8)
    ax.margins(x=0.08, y=0.1)
    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_visible(False)
    ax.tick_params(length=0, colors="#444444")
    return [pts[i] for i in front]


def encoding(rows):
    """Colour of each truncation length (and None = all terms), the position scale and the marker of each query representation."""
    # colour = number of terms kept on a log scale; "all terms" sits one step beyond the longest truncation
    lengths = sorted({n for n in (doc_style(r["doc_rep"])[0] for r in rows) if n})
    low, high = (lengths[0], lengths[-1] * 2) if lengths else (1, 2)
    cmap = plt.get_cmap("viridis")

    def position(n):
        return 1.0 if n is None else math.log(min(n, high) / low) / math.log(high / low)

    colors = {n: cmap(0.9 * (1 - position(n))) for n in lengths + [None]}
    query_reps = sorted({r["query_rep"] for r in rows})
    markers = {q: m for q, m in zip(query_reps, "osD^vP*X")}
    return {"lengths": lengths, "low": low, "cmap": cmap, "position": position, "colors": colors,
            "query_reps": query_reps, "markers": markers}


STRIP = 1.0  # inches reserved for the legends at the bottom (at scale 1)


def plot_rect(fig, scale=1.0, title=True):
    """The tight_layout rect that leaves the legend strip free."""
    return (0, STRIP * scale / fig.get_size_inches()[1], 1, 0.95 if title else 1)


def add_legends(fig, enc, scale=1.0):
    """One row of legends in the bottom strip of fig; call after tight_layout. `scale` enlarges fonts and spacing."""
    W, H = fig.get_size_inches()
    k = scale
    kw = {"frameon": False, "loc": "upper left", "fontsize": 8 * k, "columnspacing": 1.5, "borderaxespad": 0, "borderpad": 0}
    cmap, position, low, lengths = enc["cmap"], enc["position"], enc["low"], enc["lengths"]

    def at(x, y):  # inches from the bottom left corner
        return {"bbox_to_anchor": (x * k / W, y * k / H), "bbox_transform": fig.transFigure}

    # document length as a horizontal colour bar; only the shortest, a middle and the full length are named
    def heading(x, text):
        fig.text(x * k / W, 0.9 * k / H, text, fontsize=9 * k, fontweight="bold", va="top")

    heading(0.5, "Terms from documents kept")
    heading(3.0, "Stopwords in documents")
    heading(5.2, "Query processing")
    cax = fig.add_axes((0.5 * k / W, 0.5 * k / H, 1.8 * k / W, 0.14 * k / H))
    cax.imshow([[0.9 * (1 - x / 99) for x in range(100)]], cmap=cmap, vmin=0, vmax=1, aspect="auto", extent=(0, 1, 0, 1))
    cax.set_yticks([])
    top = lengths[-1] if lengths else None
    named = [(position(n), t) for n, t in [(low, str(low)), (100, "100"), (None, "all")]
             if n is None or (top is not None and low <= n <= top)]
    cax.set_xticks([x for x, _ in named])
    cax.set_xticklabels([t for _, t in named], fontsize=8 * k)
    cax.tick_params(length=2)
    for side in cax.spines.values():
        side.set_visible(False)

    fill = fig.legend([Line2D([], [], marker="o", ls="", ms=8 * k, color="#555555", mfc=f, mew=1.6) for f in ("#555555", "white")],
                      ["removed", "kept"], **at(3.0, 0.65), **kw)
    fig.add_artist(fill)
    fig.legend([Line2D([], [], marker=enc["markers"][q], ls="", ms=8 * k, color="#555555") for q in enc["query_reps"]],
               enc["query_reps"], ncol=2, **at(5.2, 0.65), **kw)


@click.command()
@click.argument("experiment", type=click.Path(exists=True, file_okay=False))
@click.option("-m", "--metric", "metrics", multiple=True, type=click.Choice(list(METRICS)),
              help="Effectiveness metric (one row each) [default: ndcg_cut_10, recall_100].")
@click.option("-c", "--cost", "costs", multiple=True, type=click.Choice(list(COSTS)),
              help="Cost measure (one column each) [default: transfer, latency-p50].")
@click.option("--mode", type=click.Choice(["isolated", "cached"]), default="isolated", show_default=True,
              help="Which query mode the transfer and latency numbers come from.")
@click.option("--host", help="Host whose results are plotted [default: the only one].")
@click.option("-o", "--output", type=click.Path(file_okay=False), help="Output directory [default: <experiment>/<host>/plots].")
def main(experiment, metrics, costs, mode, host, output):
    """Plot Pareto frontiers of the runs in EXPERIMENT (the mean over its repetitions)."""
    experiment = Path(experiment)
    host, repetitions, rows = read_experiment(experiment, host)
    metrics = metrics or ("ndcg_cut_10", "recall_100")
    costs = costs or ("transfer", "latency-p50")

    plt.rcParams.update({"font.size": 10, "font.family": "DejaVu Sans"})
    panels = {(m, c): points(rows, m, c, mode) for m in metrics for c in costs}
    fronts = {k: [pts[i] for i in pareto_front([(x, y) for x, y, _ in pts])] for k, pts in panels.items() if pts}
    enc = encoding(rows)
    colors, markers = enc["colors"], enc["markers"]

    fig, axes = plt.subplots(len(metrics), len(costs), figsize=(4.4 * len(costs) + 0.6, 3.6 * len(metrics) + 1.8),
                             squeeze=False)
    frontier = []
    for i, metric in enumerate(metrics):
        for j, cost in enumerate(costs):
            ax = axes[i][j]
            if not panels[(metric, cost)]:
                ax.set_visible(False)
                continue
            for x, y, r in draw(ax, panels[(metric, cost)], metric, cost, colors, markers):
                frontier.append({"metric": metric, "cost": cost, "doc_rep": r["doc_rep"], "query_rep": r["query_rep"],
                                 "config": r["config"], "cost_value": x, "metric_value": y,
                                 **frontier_record(r, mode)})

    fig.suptitle(f"{experiment.name} on {host}: effectiveness vs. cost ({mode} mode, {repetitions} repetition{'s' * (repetitions > 1)})",
                 fontsize=12, x=0.02, ha="left")

    fig.tight_layout(rect=plot_rect(fig))
    add_legends(fig, enc)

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
