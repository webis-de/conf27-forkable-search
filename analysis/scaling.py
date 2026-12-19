"""Effectiveness and cost against corpus size, one column per dataset.

    python3 analysis/scaling.py experiments/data/trec-*-[0-9]*0 -o experiments/data/plots/scaling   # click + matplotlib, no Docker

EXPERIMENTS are directories named <dataset>-<size> (see experiments/scaling/). Each line is one document
representation with a fixed query representation and ranking config, so only the corpus size changes. Rows are the
effectiveness metric, the index size, the data transferred per query and the median query latency. One host is used for all sizes (by default the
one with results for most sizes), because latencies differ between hosts.
"""

import csv
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import click
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.ticker import FuncFormatter, LogLocator, NullFormatter  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
import pareto  # noqa: E402

LATENCY = "latency-p50"


def label(doc_rep):
    length, nostop = pareto.doc_style(doc_rep)
    return ("first %d terms" % length if length else "all terms") + (", stopwords removed" if nostop else "")


@click.command()
@click.argument("experiments", nargs=-1, required=True, type=click.Path(exists=True, file_okay=False))
@click.option("-m", "--metric", type=click.Choice(list(pareto.METRICS)), default="ndcg_cut_10", show_default=True,
              help="Effectiveness metric (first row).")
@click.option("-d", "--docs", "doc_reps", multiple=True, help="Document representations to draw [default: raw, first10, first100].")
@click.option("-q", "--query-rep", default="strip", show_default=True, help="Query representation.")
@click.option("--ranking", "config", default="tf0.4_pl0.5_ts2.0_sat0.8", show_default=True, help="Ranking config.")
@click.option("--mode", type=click.Choice(["isolated", "cached"]), default="isolated", show_default=True,
              help="Which query mode the latency comes from.")
@click.option("--host", help="Host whose results are plotted [default: the one with results for most sizes].")
@click.option("--title", help="Figure title.")
@click.option("-o", "--output", type=click.Path(file_okay=False), default="plots", show_default=True, help="Output directory.")
def main(experiments, metric, doc_reps, query_rep, config, mode, host, title, output):
    """Plot how effectiveness, index size and latency scale with the corpus size."""
    doc_reps = doc_reps or ("raw", "first10", "first100")
    series = defaultdict(dict)  # dataset -> size -> experiment path
    for e in map(Path, experiments):
        m = re.fullmatch(r"(.*)-(\d+)", e.name)
        if m:
            series[m[1]][int(m[2])] = e
    if not series:
        raise click.ClickException("Experiment directories must be named <dataset>-<size>")
    if host is None:
        hosts = Counter(s.parents[1].name for e in experiments for s in Path(e).glob("*/rep-*/summary.csv"))
        host = hosts.most_common(1)[0][0]

    data, all_rows = {}, []  # dataset -> size -> {doc_rep: row}
    for dataset, sizes in sorted(series.items()):
        for size, e in sorted(sizes.items()):
            if not list(e.glob(f"{host}/rep-*/summary.csv")):
                continue
            rows = pareto.read_experiment(e, host)[2]
            all_rows += rows
            data.setdefault(dataset, {})[size] = {r["doc_rep"]: r for r in rows
                                                  if r["query_rep"] == query_rep and r["config"] == config}
    enc = pareto.encoding(all_rows)
    panels = [(metric, pareto.METRICS[metric], False), ("index_size_bytes", "Index size [MB]", True),
              (f"{mode}.avg_kb", "Data transferred per query [KB]", True), (f"{mode}.p50_ms", "Median query latency [ms]", True)]
    scale = {"index_size_bytes": 1e-6}

    plt.rcParams.update({"font.size": 10, "font.family": "DejaVu Sans"})
    fig, axes = plt.subplots(len(panels), len(data), figsize=(3.4 * len(data) + 0.6, 3.0 * len(panels) + 1.4), squeeze=False)
    records = []
    for j, (dataset, by_size) in enumerate(data.items()):
        sizes = sorted(by_size)
        for i, (column, ylabel, log) in enumerate(panels):
            ax = axes[i][j]
            for doc_rep in doc_reps:
                xs = [s for s in sizes if doc_rep in by_size[s]]
                ys = [pareto.number(by_size[s][doc_rep], column) * scale.get(column, 1.0) for s in xs]
                length, nostop = pareto.doc_style(doc_rep)
                color = enc["colors"][length]
                ax.plot(xs, ys, marker="o", color=color, mfc=color if nostop else "white", mew=1.6, lw=1.6, ms=6)
                records += [{"dataset": dataset, "size": x, "doc_rep": doc_rep, "column": column, "value": y}
                            for x, y in zip(xs, ys)]
            if log:
                ax.set_yscale("log")
                ax.yaxis.set_major_locator(LogLocator(base=10, subs=(1, 2, 5), numticks=12))
                ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
                ax.yaxis.set_minor_formatter(NullFormatter())
            ax.set_xticks(sizes)
            ax.set_xticklabels([f"{s // 1000}k" for s in sizes])
            ax.set_ylabel(ylabel if j == 0 else "")
            ax.set_xlabel("Documents in the corpus" if i == len(panels) - 1 else "")
            if i == 0:
                ax.set_title(dataset, fontsize=10, loc="left", fontweight="bold")
            ax.set_axisbelow(True)
            ax.grid(True, color="#e6e8ec", linewidth=0.8)
            for side in ("top", "right", "left", "bottom"):
                ax.spines[side].set_visible(False)
            ax.tick_params(length=0, colors="#444444")
    fig.suptitle(title or f"Scaling with the corpus size ({host}, {query_rep} queries)", fontsize=12, x=0.02, ha="left")
    fig.tight_layout(rect=(0, 0.9 / fig.get_size_inches()[1], 1, 0.95))
    handles = [Line2D([], [], marker="o", color=enc["colors"][pareto.doc_style(d)[0]], lw=1.6,
                      mfc=enc["colors"][pareto.doc_style(d)[0]] if pareto.doc_style(d)[1] else "white", mew=1.6)
               for d in doc_reps]
    fig.legend(handles, [label(d) for d in doc_reps], loc="lower left", ncol=len(doc_reps), frameon=False, fontsize=9,
               bbox_to_anchor=(0.02, 0.0))

    out = Path(output)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "scaling.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["dataset", "size", "doc_rep", "column", "value"])
        writer.writeheader()
        writer.writerows(records)
    click.echo(f"wrote {out / 'scaling.csv'}")
    for ext in ("png", "pdf"):
        fig.savefig(out / f"scaling.{ext}", dpi=200)
        click.echo(f"wrote {out / f'scaling.{ext}'}")


if __name__ == "__main__":
    main()
