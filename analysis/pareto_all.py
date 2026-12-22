"""One figure with the Pareto frontiers of several experiments (one column each), e.g. all datasets at one corpus size.

    python3 analysis/pareto_all.py experiments/data/trec-*-5000 -o plots/5000   # needs click and matplotlib, no Docker

Columns are the experiments, rows are pairs of an effectiveness metric (y-axis: nDCG@10, Recall@100) and a cost
measure (x-axis: data transferred per query). Results are averaged over all hosts and repetitions; effectiveness and
transfer do not depend on the host. The encoding of the runs is the one of pareto.py.
"""

import csv
import re
import shutil
import sys
from pathlib import Path

import click
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FuncFormatter, MaxNLocator, NullFormatter, NullLocator  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
import pareto  # noqa: E402
from scaling import log_ticks, top_tick  # noqa: E402

PAPER_DIR = Path(__file__).resolve().parent.parent / "paper" / "figures"
LEGEND_SCALE = 1.2


def read_all_hosts(experiment):
    """Rows averaged over every host and repetition of an experiment."""
    hosts = sorted({s.parents[1].name for s in experiment.glob("*/rep-*/summary.csv")})
    if not hosts:
        raise click.ClickException(f"No <host>/rep-N/summary.csv in {experiment}; run `forkbench eval` first")
    groups = {}
    for host in hosts:
        for row in pareto.read_experiment(experiment, host)[2]:
            groups.setdefault((row["doc_rep"], row["query_rep"], row["config"]), []).append(row)
    rows = []
    for members in groups.values():
        row = dict(members[0])
        for key in row:
            values = [pareto.number(m, key) for m in members]
            if key not in ("doc_rep", "query_rep", "config") and None not in values:
                row[key] = sum(values) / len(values)
        rows.append(row)
    return rows


@click.command()
@click.argument("experiments", nargs=-1, required=True, type=click.Path(exists=True, file_okay=False))
@click.option("-m", "--metric", "metrics", multiple=True, type=click.Choice(list(pareto.METRICS)),
              help="Effectiveness metric (y-axis) [default: ndcg_cut_10, recall_100].")
@click.option("-c", "--cost", "costs", multiple=True, type=click.Choice(list(pareto.COSTS)),
              help="Cost measure (one row each) [default: transfer].")
@click.option("--mode", type=click.Choice(["isolated", "cached"]), default="isolated", show_default=True,
              help="Which query mode the transfer and latency numbers come from.")
@click.option("--columns", type=click.IntRange(min=1), default=3, show_default=True,
              help="Corpora per row of panels; further corpora wrap into additional blocks of rows.")
@click.option("--row-height", type=float, default=2.3, show_default=True,
              help="Height in inches of each row of panels (used for up to two rows).")
@click.option("--title", help="Figure title.")
@click.option("-o", "--output", type=click.Path(file_okay=False), default="plots", show_default=True,
              help="Output directory.")
@click.option("--paper-dir", type=click.Path(file_okay=False),
              help="Also copy pareto.pdf here as pareto-<name>.pdf, where <name> is the last component of --output "
                   f"(the paper figures are in {PAPER_DIR}).")
def main(experiments, metrics, costs, mode, columns, row_height, title, output, paper_dir):
    """Plot the Pareto frontiers of EXPERIMENTS side by side."""
    costs = costs or ("transfer",)
    metrics = metrics or ("ndcg_cut_10", "recall_100")
    rows_spec = [(m, c) for m in metrics for c in costs]
    data = {Path(e).name: read_all_hosts(Path(e)) for e in experiments}
    enc = pareto.encoding([r for rows in data.values() for r in rows])

    plt.rcParams.update({"font.size": 12, "xtick.major.pad": 2, "ytick.major.pad": 2, "font.family": "DejaVu Sans"})
    ncols = min(columns, len(data))
    blocks = -(-len(data) // ncols)
    nrows = blocks * len(rows_spec)
    fig, axes = plt.subplots(nrows, ncols, figsize=(8.1, (row_height if nrows <= 2 else 1.9) * nrows + 1.3), squeeze=False)
    for k in range(len(data), blocks * ncols):
        for i in range(len(rows_spec)):
            axes[k // ncols * len(rows_spec) + i][k % ncols].axis("off")
    frontier = []
    for j, (name, rows) in enumerate(data.items()):
        block, col = divmod(j, ncols)
        for i, (metric, cost) in enumerate(rows_spec):
            ax = axes[block * len(rows_spec) + i][col]
            pts = pareto.points(rows, metric, cost, mode)
            for x, y, r in pareto.draw(ax, pts, metric, cost, enc["colors"], enc["markers"]):
                frontier.append({"experiment": name, "metric": metric, "cost": cost, "doc_rep": r["doc_rep"], "query_rep": r["query_rep"],
                                 "config": r["config"], "cost_value": x, "metric_value": y,
                                 **pareto.frontier_record(r, mode)})
            ax.set_xscale("log")
            ax.set_xticks(log_ticks(*ax.get_xlim(), force_top=False, minimum=1))
            ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
            ax.xaxis.set_minor_locator(NullLocator())
            ymax = ax.dataLim.ymax
            top = top_tick(ymax, False)
            ax.set_ylim(top=top)
            ax.set_yticks([t for t in MaxNLocator(nbins=3).tick_values(0, ymax) if ax.get_ylim()[0] <= t <= top])
            ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.2f}".replace("0.", ".", 1) if 0 < v < 1 else f"{v:.2f}"))
            if i == 0:
                dataset = re.sub(r"-\d+$", "", name)
                ax.set_title(pareto.DATASET_NAMES.get(dataset, dataset), fontsize=12.5, loc="center", fontweight="bold")
            if col > 0:
                ax.set_ylabel("")
            if i < len(rows_spec) - 1:
                ax.set_xlabel("")
    if title:
        fig.suptitle(title, fontsize=14, x=0.02, ha="left")
    scale = min(LEGEND_SCALE, (fig.get_size_inches()[0] - 0.2) / 7.6)  # the legend row is about 7.6 inches wide at scale 1
    fig.tight_layout(rect=pareto.plot_rect(fig, scale, bool(title)), w_pad=0.1)
    pareto.add_legends(fig, enc, scale)

    out = Path(output)
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "pareto_frontier.csv", "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(frontier[0]) if frontier else ["experiment"])
        writer.writeheader()
        writer.writerows(frontier)
    click.echo(f"wrote {out / 'pareto_frontier.csv'}")
    for ext in ("png", "pdf"):
        fig.savefig(out / f"pareto.{ext}", dpi=200)
        click.echo(f"wrote {out / f'pareto.{ext}'}")
    if paper_dir:
        paper = Path(paper_dir)
        paper.mkdir(parents=True, exist_ok=True)
        target = paper / f"pareto-{out.name}.pdf"
        shutil.copy2(out / "pareto.pdf", target)
        click.echo(f"copied {target}")


if __name__ == "__main__":
    main()
