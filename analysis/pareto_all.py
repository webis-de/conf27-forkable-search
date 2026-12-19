"""One figure with the Pareto frontiers of several experiments (one column each), e.g. all datasets at one corpus size.

    python3 analysis/pareto_all.py experiments/data/trec-*-5000 -o plots/5000   # needs click and matplotlib, no Docker

Rows are cost measures (index size, data transferred per query), columns are the experiments, the y-axis is one
effectiveness metric. Results are averaged over all hosts and repetitions; effectiveness, index size and transfer do
not depend on the host. The encoding of the runs is the one of pareto.py.
"""

import csv
import sys
from pathlib import Path

import click
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FuncFormatter, LogLocator, NullFormatter  # noqa: E402

sys.path.insert(0, str(Path(__file__).parent))
import pareto  # noqa: E402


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
@click.option("-m", "--metric", type=click.Choice(list(pareto.METRICS)), default="recip_rank", show_default=True,
              help="Effectiveness metric (y-axis).")
@click.option("-c", "--cost", "costs", multiple=True, type=click.Choice(list(pareto.COSTS)),
              help="Cost measure (one row each) [default: index-size, transfer].")
@click.option("--mode", type=click.Choice(["isolated", "cached"]), default="isolated", show_default=True,
              help="Which query mode the transfer and latency numbers come from.")
@click.option("--title", help="Figure title.")
@click.option("-o", "--output", type=click.Path(file_okay=False), default="plots", show_default=True,
              help="Output directory.")
def main(experiments, metric, costs, mode, title, output):
    """Plot the Pareto frontiers of EXPERIMENTS side by side."""
    costs = costs or ("index-size", "transfer")
    data = {Path(e).name: read_all_hosts(Path(e)) for e in experiments}
    enc = pareto.encoding([r for rows in data.values() for r in rows])

    plt.rcParams.update({"font.size": 10, "font.family": "DejaVu Sans"})
    fig, axes = plt.subplots(len(costs), len(data), figsize=(3.6 * len(data) + 0.6, 3.3 * len(costs) + 2.0), squeeze=False)
    frontier = []
    for j, (name, rows) in enumerate(data.items()):
        for i, cost in enumerate(costs):
            ax = axes[i][j]
            pts = pareto.points(rows, metric, cost, mode)
            for x, y, r in pareto.draw(ax, pts, metric, cost, enc["colors"], enc["markers"]):
                frontier.append({"experiment": name, "cost": cost, "doc_rep": r["doc_rep"], "query_rep": r["query_rep"],
                                 "config": r["config"], "cost_value": x, "metric_value": y,
                                 **pareto.frontier_record(r, mode)})
            ax.set_xscale("log")
            ax.xaxis.set_major_locator(LogLocator(base=10, subs=(1, 3), numticks=6))
            ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
            ax.xaxis.set_minor_formatter(NullFormatter())
            if i == 0:
                ax.set_title(name, fontsize=10, loc="left", fontweight="bold")
            if j > 0:
                ax.set_ylabel("")
    fig.suptitle(title or f"{pareto.METRICS[metric]} vs. cost", fontsize=12, x=0.02, ha="left")
    fig.tight_layout(rect=pareto.plot_rect(fig))
    pareto.add_legends(fig, enc)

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


if __name__ == "__main__":
    main()
