import functools
import json
import sys
from pathlib import Path

import click

from . import __version__
from . import config as C
from . import docker
from . import tira


def log(msg):
    click.echo(msg, err=True)


def experiment_options(fn):
    """Options shared by every command that needs an experiment config."""
    opts = [
        click.argument("experiments", nargs=-1, type=click.Path(exists=True, dir_okay=False)),
        click.option("-d", "--dataset", help="ir_datasets id (e.g. cranfield or nfcorpus/test) or a TIRA dataset directory."),
        click.option("-n", "--name", help="Run name (directory under --output)."),
        click.option("-o", "--output", help="Parent directory for runs [default: experiments/data]."),
        click.option("--host", help="Name of this machine in the results [default: $FORKBENCH_HOST or the hostname]."),
        click.option("--repetitions", type=click.IntRange(min=1), help="Repeat the query runs N times, each in its own rep-N directory [default: 1]."),
        click.option(
            "-s", "--set", "overrides", multiple=True, metavar="KEY=VALUE",
            help="Override any config key, e.g. -s ranking.pageLength=0.5,0.85 -s query.limit=20.",
        ),
    ]
    for opt in reversed(opts):
        fn = opt(fn)

    @functools.wraps(fn)
    def wrapper(*args, experiments, dataset, name, output, host, repetitions, overrides, **kwargs):
        if len(experiments) > 1 and (name or dataset):
            raise click.UsageError("--name and --dataset cannot be combined with several experiment files")
        failed = []
        for experiment in experiments or [None]:
            if len(experiments) > 1:
                log(f"=== {experiment}")
            try:
                try:
                    cfg = C.load_config(
                        experiment, overrides, dataset=dataset, name=name, output=output, host=host, repetitions=repetitions
                    )
                except (C.ConfigError, OSError) as e:
                    raise click.ClickException(str(e))
                fn(*args, cfg=cfg, **kwargs)
            except click.ClickException as e:
                if len(experiments) < 2:
                    raise
                log(f"Error: {e.format_message()}")
                failed.append(experiment)
        if failed:
            raise click.ClickException(f"{len(failed)} of {len(experiments)} experiments failed: {', '.join(failed)}")

    return wrapper


force_option = click.option("--force", is_flag=True, help="Ignore cached results and redo the stage.")


DELEGATED = {"sample", "build", "query", "eval", "run", "report"}


def _download_on_host(command, args):
    """TIRA datasets are downloaded here, where the user is logged in; the container reads the local copy.

    Returns the output and sites directories, which may be symlinks to places the container has to mount."""
    cmd = main.commands[command]
    params = cmd.make_context(command, list(args), resilient_parsing=True).params
    paths = [C.DEFAULTS["output"], C.DEFAULTS["sites"]]
    if command == "report" or not (params.get("dataset") or params.get("experiments") or params.get("overrides")):
        return paths
    cfgs = []
    for experiment in params["experiments"] or [None]:
        try:
            cfgs.append((experiment, C.load_config(
                experiment, params["overrides"], dataset=params["dataset"], name=params["name"], output=params["output"]
            )))
        except (C.ConfigError, OSError):
            return paths  # the command reports the problem itself
    paths = [p for _, cfg in cfgs for p in (cfg["output"], cfg["sites"])]
    if "--dry-run" in args:
        return paths
    if len(cfgs) > 1:
        log(f"Preparing the datasets of {len(cfgs)} experiments")
    for i, (experiment, cfg) in enumerate(cfgs, 1):
        if len(cfgs) > 1:
            ds = tira.dataset_id(cfg)
            state = "no download needed" if ds is None else "already downloaded" if tira.is_materialized(cfg) else "downloading from TIRA"
            log(f"  [{i}/{len(cfgs)}] {cfg['dataset']} ({experiment}): {state}")
        tira.materialize(cfg, log=log)
    if len(cfgs) > 1:
        log("All datasets are ready\n")
    return paths


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
@click.version_option(__version__, prog_name="forkbench")
@click.pass_context
def main(ctx):
    """Run and evaluate Pagefind retrieval experiments.

    Stages (each is cached under experiments/data/<name>/<host>/rep-<N>/ and can be run alone):

    \b
      build   dataset -> static HTML -> Pagefind index
      query   run queries in headless Chromium -> TREC runs + efficiency metrics
      eval    score run files (MAP, nDCG, ...) -> metrics + summary.csv
      run     build + query + eval
      report  compare results across runs
      serve   try the search engine of a run in your browser

    Outside the Docker image, these commands transparently run inside it
    (set up with `forkbench verify-installation`); paths are relative to the
    current directory.
    """
    argv = sys.argv[1:]
    if ctx.invoked_subcommand in DELEGATED and not docker.inside_container() and not {"-h", "--help"} & set(argv):
        try:
            paths = _download_on_host(ctx.invoked_subcommand, argv[argv.index(ctx.invoked_subcommand) + 1:])
            code = docker.run_forkbench(argv, link_paths=paths)
        except (docker.DockerError, tira.TiraError) as e:
            raise click.ClickException(str(e))
        ctx.exit(code)


def ensure_sites_dir():
    """Make sure the sites directory exists, linking it to a temporary directory if not."""
    sites = Path(C.DEFAULTS["sites"])
    if sites.exists():
        return f"sites directory {sites}"
    import tempfile

    target = tempfile.mkdtemp(prefix="forkbench-sites-")
    sites.parent.mkdir(parents=True, exist_ok=True)
    sites.unlink(missing_ok=True)  # a dangling symlink
    sites.symlink_to(target, target_is_directory=True)
    return f"sites directory {sites} (new symlink to temporary directory {target})"


@main.command("verify-installation")
@click.option("--rebuild", is_flag=True, help="Rebuild the Docker image even if it already exists.")
def verify_installation(rebuild):
    """Check Docker, build the forkbench image if needed, and test its components."""
    try:
        docker.require_docker()
        click.echo("ok  docker is available")
        if rebuild or not docker.image_exists():
            log(f"Building Docker image '{docker.IMAGE}' (this takes a few minutes the first time)")
            docker.build_image()
        click.echo(f"ok  docker image '{docker.IMAGE}' is available")
    except docker.DockerError as e:
        raise click.ClickException(str(e))

    try:
        click.echo(f"ok  {ensure_sites_dir()}")
    except OSError as e:
        raise click.ClickException(f"Cannot create the sites directory: {e}")

    failed = False
    for description, args, entrypoint in docker.self_checks():
        ok, output = docker.run_in_image(*args, entrypoint=entrypoint)
        click.echo(f"{'ok ' if ok else 'FAIL'} {description}")
        if not ok:
            failed = True
            log(output)
    if failed:
        raise click.ClickException("Installation verification failed")
    click.echo("Everything is set up.")


@main.command()
@experiment_options
def sample(cfg):
    """Write the document ids and qrels of a sampled corpus (docs.sample) to <output>/<name>/sample/."""
    from . import datasets

    if not cfg["docs"]["sample"]:
        raise click.ClickException(f"{cfg['name'] or cfg['dataset']} has no docs.sample")
    datasets.ensure_sample(cfg, log=log)
    click.echo(C.sample_dir(cfg))


@main.command()
@experiment_options
@force_option
def build(cfg, force):
    """Generate HTML from the dataset and build the Pagefind index."""
    from . import stages

    stages.build(cfg, force=force, log=log)
    click.echo(C.run_dir(cfg))


@main.command()
@experiment_options
@force_option
@click.option("--rebuild", is_flag=True, help="Also rebuild the index.")
def query(cfg, force, rebuild):
    """Run the queries against the index (builds it first if needed)."""
    from . import stages

    stages.query(cfg, force=force, rebuild=rebuild, log=log)
    click.echo(C.run_dir(cfg))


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
        click.echo(f"run dir : {C.run_dir(cfg)}\nhost    : {cfg['host']}  repetitions: {cfg['repetitions']}\nsites   : {cfg['sites']}")
        docs = {k: v for k, v in cfg["docs"].items() if k != "representations"}
        click.echo(f"dataset : {cfg['dataset']}  docs: {json.dumps(docs)}")
        click.echo(f"modes   : {', '.join(cfg['query']['modes'])}  limit: {cfg['query']['limit']}")
        click.echo("document representations: " + ", ".join(f"{n}={json.dumps(s)}" for n, s in C.doc_reps(cfg)))
        click.echo("query representations   : " + ", ".join(f"{n}={json.dumps(s)}" for n, s in C.query_reps(cfg)))
        click.echo(f"ranking configs: {len(grid)}")
        for ranking in grid:
            click.echo(f"  {C.ranking_name(ranking)}")
        n = len(C.doc_reps(cfg)) * len(C.query_reps(cfg)) * len(grid) * cfg["repetitions"]
        click.echo(f"{len(C.doc_reps(cfg))} indexes, {n} query runs")
        return
    stages.run(cfg, force=force, log=log)
    click.echo(C.run_dir(cfg))


@main.command()
@click.argument("path", type=click.Path(exists=True, file_okay=False))
@click.option("-d", "--docs", "doc_rep", help="Document representation to serve [default: the only one].")
@click.option("-p", "--port", default=8000, show_default=True, help="Port on localhost.")
@click.option("-r", "--ranking", multiple=True, metavar="KEY=NUMBER", help="Pagefind ranking option, e.g. -r pageLength=0.5.")
def serve(path, doc_rep, port, ranking):
    """Serve a built search engine in your browser.

    PATH is an experiment directory (choose the document representation with -d) or a site
    directory under experiments/sites.
    """
    from . import serving

    if not docker.inside_container():
        try:
            code = docker.run_forkbench(sys.argv[1:], ports=[port], link_paths=[path, C.DEFAULTS["sites"]])
        except docker.DockerError as e:
            raise click.ClickException(str(e))
        sys.exit(code)
    try:
        site = serving.find_site(path, doc_rep)
    except ValueError as e:
        raise click.ClickException(str(e))
    try:
        server = serving.make_server(site, "0.0.0.0", port, serving.parse_ranking(ranking))
    except (ValueError, OSError) as e:
        raise click.ClickException(str(e))
    click.echo(f"Search engine at http://localhost:{port}/ (Ctrl-C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


@main.command()
@click.argument("run_dirs", nargs=-1, required=True, type=click.Path(exists=True, file_okay=False))
@click.option("-f", "--format", "fmt", type=click.Choice(["table", "csv", "md"]), default="table")
@click.option("-c", "--columns", help="Comma-separated column names [default: key metrics].")
@click.option("--host", "only_host", help="Only report results measured on this host.")
@click.option("--per-repetition", is_flag=True, help="One row per repetition instead of the mean over repetitions.")
def report(run_dirs, fmt, columns, only_host, per_repetition):
    """Compare results of one or more run directories.

    Repetitions on the same host are averaged (columns named <metric>_std hold the standard deviation).
    """
    from . import report as R

    rows = R.gather(run_dirs, host=only_host, per_repetition=per_repetition)
    if not rows:
        raise click.ClickException("No metrics found; run `forkbench run` first")
    cols = R.pick_columns(rows, [c.strip() for c in columns.split(",")] if columns else None)
    click.echo(R.render(rows, cols, fmt), nl=False)


if __name__ == "__main__":
    sys.exit(main())
