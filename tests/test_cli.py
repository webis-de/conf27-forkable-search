from click.testing import CliRunner

from forkbench.cli import main


def invoke(*args):
    return CliRunner().invoke(main, list(args))


def test_dry_run_lists_the_grid():
    r = invoke("run", "-d", "cranfield", "-s", "ranking.pageLength=0.5,0.85", "--dry-run")
    assert r.exit_code == 0, r.output
    assert "ranking configs: 2" in r.output
    assert "pl0.5" in r.output and "pl0.85" in r.output


def test_dry_run_reads_experiment_file_and_flags_override_it(tmp_path):
    exp = tmp_path / "e.yaml"
    exp.write_text("name: from-file\ndataset: cranfield\n")
    r = invoke("run", str(exp), "-o", str(tmp_path), "-n", "from-flag", "--dry-run")
    assert r.exit_code == 0, r.output
    assert str(tmp_path / "from-flag") in r.output


def test_missing_dataset_is_a_clean_error():
    r = invoke("run", "--dry-run")
    assert r.exit_code == 1
    assert "No dataset" in r.stderr


def test_unknown_override_key_is_a_clean_error():
    r = invoke("run", "-d", "cranfield", "-s", "nonsense=1", "--dry-run")
    assert r.exit_code == 1
    assert "Unknown config key" in r.stderr


def test_eval_and_report_without_runs_fail_cleanly(tmp_path):
    r = invoke("eval", "-d", "cranfield", "-o", str(tmp_path))
    assert r.exit_code == 1 and "No run found" in r.stderr

    (tmp_path / "empty").mkdir()
    r = invoke("report", str(tmp_path / "empty"))
    assert r.exit_code == 1 and "No metrics found" in r.stderr


def test_tira_datasets_are_downloaded_on_the_host_before_delegating(monkeypatch, tmp_path):
    seen = {}
    monkeypatch.setattr("forkbench.tira.materialize", lambda cfg, log=None: seen.update(cfg=cfg))
    monkeypatch.setattr("forkbench.docker.run_forkbench", lambda argv, ports=(), link_paths=(): seen.update(argv=argv) or 0)
    monkeypatch.setattr("forkbench.docker.inside_container", lambda: False)
    argv = ["forkbench", "build", "-d", "lsr-benchmark/x", "-o", str(tmp_path)]
    monkeypatch.setattr("sys.argv", argv)
    invoke("build", "-d", "lsr-benchmark/x", "-o", str(tmp_path))
    assert seen["cfg"]["dataset"] == "lsr-benchmark/x"
    assert seen["argv"] == argv[1:]


def test_several_experiment_files_are_all_run(tmp_path):
    files = []
    for name in ("a", "b"):
        f = tmp_path / f"{name}.yaml"
        f.write_text(f"name: {name}\ndataset: cranfield\n")
        files.append(str(f))
    r = invoke("run", *files, "-o", str(tmp_path), "--dry-run")
    assert r.exit_code == 0 and r.output.count("=== ") == 2
    assert f"{tmp_path}/a" in r.output and f"{tmp_path}/b" in r.output
    assert invoke("run", *files, "-n", "x", "--dry-run").exit_code != 0

    bad = tmp_path / "bad.yaml"
    bad.write_text("dataset: cranfield\nnonsense: 1\n")
    r = invoke("run", files[0], str(bad), "--dry-run")
    assert r.exit_code != 0 and "1 of 2 experiments failed" in r.output and r.output.count("=== ") == 2
