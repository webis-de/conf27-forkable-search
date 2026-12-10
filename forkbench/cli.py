import functools
import json
import sys
from pathlib import Path

import click

from . import __version__
from . import config as C


def log(msg):
    click.echo(msg, err=True)


def experiment_options(fn):
    """Options shared by every command that needs an experiment config."""
    opts = [
        click.argument("experiment", required=False, type=click.Path(exists=True, dir_okay=False)),
        click.option("-d", "--dataset", help="ir_datasets id, e.g. cranfield or nfcorpus/test."),
        click.option("-n", "--name", help="Run name (directory under --output)."),
        click.option("-o", "--output", help="Parent directory for runs [default: runs]."),
        click.option(
            "-s", "--set", "overrides", multiple=True, metavar="KEY=VALUE",
            help="Override any config key, e.g. -s ranking.pageLength=0.5,0.85 -s query.limit=20.",
        ),
    ]
    for opt in reversed(opts):
        fn = opt(fn)

    @functools.wraps(fn)
    def wrapper(*args, experiment, dataset, name, output, overrides, **kwargs):
        try:
            cfg = C.load_config(
                experiment, overrides, dataset=dataset, name=name, output=output
            )
        except (C.ConfigError, OSError) as e:
            raise click.ClickException(str(e))
        return fn(*args, cfg=cfg, **kwargs)

    return wrapper


force_option = click.option("--force", is_flag=True, help="Ignore cached results and redo the stage.")


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(__version__, prog_name="forkbench")
def main():
    """Run and evaluate Pagefind retrieval experiments.

    Stages (each is cached under runs/<name>/ and can be run alone):

    \b
      build   dataset -> static HTML -> Pagefind index
      query   run queries in headless Chromium -> TREC runs + efficiency metrics
      eval    score run files (MAP, nDCG, ...) -> metrics + summary.csv
      run     build + query + eval
      report  compare results across runs
    """


@main.command()
@experiment_options
@force_option
def build(cfg, force):
    """Generate HTML from the dataset and build the Pagefind index."""
    from . import stages

    store = stages.build(cfg, force=force, log=log)
    click.echo(store.root)


@main.command()
@experiment_options
@force_option
@click.option("--rebuild", is_flag=True, help="Also rebuild the index.")
def query(cfg, force, rebuild):
    """Run the queries against the index (builds it first if needed)."""
    from . import stages

    store = stages.query(cfg, force=force, rebuild=rebuild, log=log)
    click.echo(store.root)


@main.command("eval")
@experiment_options
@click.option("-m", "--metrics", help="Comma-separated pytrec_eval measures, e.g. map,ndcg_cut_10,recall_100.")
def eval_(cfg, metrics):
    """Evaluate existing run files; does not touch the browser."""
    from . import stages

    if metrics:
        cfg["eval"]["metrics"] = [m.strip() for m in metrics.split(",") if m.strip()]
    if not C.run_dir(cfg).exists():
        raise click.ClickException(f"No run found at {C.run_dir(cfg)}; run `forkbench query` first")
    if not stages.evaluate(cfg, log=log):
        raise click.ClickException("No run files found; run `forkbench query` first")


@main.command()
@experiment_options
@force_option
@click.option("--dry-run", is_flag=True, help="Print the planned configs and exit.")
def run(cfg, force, dry_run):
    """Build, query and evaluate in one go."""
    from . import stages

    if dry_run:
        grid = C.ranking_grid(cfg)
        click.echo(f"run dir : {C.run_dir(cfg)}")
        click.echo(f"dataset : {cfg['dataset']}  docs: {json.dumps(cfg['docs'])}")
        click.echo(f"modes   : {', '.join(cfg['query']['modes'])}  limit: {cfg['query']['limit']}")
        click.echo(f"configs : {len(grid)}")
        for ranking in grid:
            click.echo(f"  {C.ranking_name(ranking)}")
        return
    stages.run(cfg, force=force, log=log)
    click.echo(C.run_dir(cfg))


@main.command()
@click.argument("run_dirs", nargs=-1, required=True, type=click.Path(exists=True, file_okay=False))
@click.option("-f", "--format", "fmt", type=click.Choice(["table", "csv", "md"]), default="table")
@click.option("-c", "--columns", help="Comma-separated column names [default: key metrics].")
def report(run_dirs, fmt, columns):
    """Compare results of one or more run directories."""
    from . import report as R

    rows = R.gather(run_dirs)
    if not rows:
        raise click.ClickException("No metrics found; run `forkbench run` first")
    cols = R.pick_columns(rows, [c.strip() for c in columns.split(",")] if columns else None)
    click.echo(R.render(rows, cols, fmt), nl=False)


if __name__ == "__main__":
    sys.exit(main())
