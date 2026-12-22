"""Effectiveness and cost against corpus size, one column per dataset.

    python3 analysis/scaling.py experiments/data/trec-*-[0-9]*0 -o experiments/data/plots/scaling   # click + matplotlib, no Docker

EXPERIMENTS are directories named <dataset>-<size> (see experiments/scaling/). Each line is one document
representation with a fixed query representation and ranking config, so only the corpus size changes. Rows are the
effectiveness metric, the index size, the data transferred per query and the median query latency. One host is used for all sizes (by default the
one with results for most sizes), because latencies differ between hosts.
"""

import csv
import re
import shutil
import sys
from collections import Counter, defaultdict
from pathlib import Path

import click
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.ticker import FuncFormatter, MaxNLocator, NullFormatter, NullLocator  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
import pareto  # noqa: E402

LATENCY = "latency-p50"


PAPER_DIR = Path(__file__).resolve().parent.parent / "paper" / "figures"
PAPER_OUTPUTS = ("scaling.pdf", "scaling.png")  # files of the output directory that are copied to the paper


DATASET_NAMES = pareto.DATASET_NAMES


def top_tick(vmax, log):
    """Smallest tick value of the axis at or above vmax, so that the upper end of the y-axis always carries a number."""
    if log:
        for exp in range(-6, 12):
            for m in (1, 2, 5):
                if m * 10.0**exp >= vmax:
                    return m * 10.0**exp
    ticks = MaxNLocator(nbins=3).tick_values(0, vmax)
    return next(t for t in ticks if t >= vmax)


def log_ticks(lo, top, force_top=True, minimum=3):
    """Few ticks on a log axis: decades if there are enough of them, else finer steps; with force_top the top is a tick."""
    for subs in ((1,), (1, 3), (1, 2, 5)):
        ticks = [m * 10.0**e for e in range(-6, 12) for m in subs if lo <= m * 10.0**e <= top * 1.0001]
        if force_top and top not in ticks:
            ticks = [t for t in ticks if t < top * 0.8] + [top]
        if len(ticks) >= minimum:
            break
    return ticks


def label(doc_rep):
    length, nostop = pareto.doc_style(doc_rep)
    return ("First %d terms" % length if length else "All terms") + (", stopwords removed" if nostop else "")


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
@click.option("--paper-dir", type=click.Path(file_okay=False), default=str(PAPER_DIR), show_default=True,
              help="Also copy the main outputs here.")
@click.option("--no-paper", is_flag=True, help="Do not copy anything to the paper directory.")
def main(experiments, metric, doc_reps, query_rep, config, mode, host, title, output, paper_dir, no_paper):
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
              (f"{mode}.avg_kb", "Traffic [MB/Query]", True), (f"{mode}.p50_ms", "Latency [s]", True)]
    scale = {"index_size_bytes": 1e-6, f"{mode}.avg_kb": 1e-3, f"{mode}.p50_ms": 1e-3}

    plt.rcParams.update({"font.size": 13, "font.family": "DejaVu Sans"})
    fig, axes = plt.subplots(len(panels), len(data), figsize=(1.95 * len(data) + 1.0, 2.0 * len(panels) + 1.2), squeeze=False, layout="constrained")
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
                ax.plot(xs, ys, marker="o", color=color, mfc=color if nostop else "white", mew=1.6, lw=1.6, ms=6, clip_on=False)
                records += [{"dataset": dataset, "size": x, "doc_rep": doc_rep, "column": column, "value": y}
                            for x, y in zip(xs, ys)]
            if log:
                ax.set_yscale("log")
                ax.yaxis.set_minor_locator(NullLocator())
                ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
                ax.yaxis.set_minor_formatter(NullFormatter())
            ymax = ax.dataLim.ymax
            top = top_tick(ymax, log)
            ax.set_ylim(top=top)
            if log:
                ax.set_yticks(log_ticks(ax.get_ylim()[0], top))
            else:
                ticks = [t for t in MaxNLocator(nbins=3).tick_values(0, ymax) if ax.get_ylim()[0] <= t <= top]
                ax.set_yticks(ticks)
            ticks = sizes[1::2]
            ax.set_xticks(ticks)
            ax.set_xticklabels([f"{s // 1000}k" for s in ticks])
            ax.set_ylabel(ylabel if j == 0 else "")
            ax.set_xlabel("Documents" if i == len(panels) - 1 else "")
            if i == 0:
                ax.set_title(DATASET_NAMES.get(dataset, dataset), fontsize=13, loc="center", fontweight="bold")
            ax.set_axisbelow(True)
            ax.grid(True, color="#e6e8ec", linewidth=0.8)
            for side in ("top", "right", "left", "bottom"):
                ax.spines[side].set_visible(False)
            ax.tick_params(length=0, colors="#444444")
    if title:
        fig.suptitle(title, fontsize=12, x=0.02, ha="left")
    fig.align_ylabels(axes[:, 0])
    handles = [Line2D([], [], marker="o", color=enc["colors"][pareto.doc_style(d)[0]], lw=1.6,
                      mfc=enc["colors"][pareto.doc_style(d)[0]] if pareto.doc_style(d)[1] else "white", mew=1.6)
               for d in doc_reps]
    handles.insert(0, Line2D([], [], color="none"))
    fig.legend(handles, ["Document representation:"] + [label(d) for d in doc_reps], loc="outside lower center", ncol=len(doc_reps) + 1, frameon=False, fontsize=12)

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
    if not no_paper:
        paper = Path(paper_dir)
        paper.mkdir(parents=True, exist_ok=True)
        for name in PAPER_OUTPUTS:
            shutil.copy2(out / name, paper / name)
            click.echo(f"copied {paper / name}")


if __name__ == "__main__":
    main()
