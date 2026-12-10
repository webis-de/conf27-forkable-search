import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "analysis"))

from pareto import pareto_front  # noqa: E402


def test_front_maximises_y_and_minimises_x():
    #        x  y
    pts = [(1, 0.1), (2, 0.5), (3, 0.4), (4, 0.9), (2, 0.3)]
    assert pareto_front(pts) == [0, 1, 3]


def test_ties_in_cost_keep_only_the_more_effective_run():
    assert pareto_front([(1, 0.2), (1, 0.6)]) == [1]


def test_repetitions_of_one_host_are_averaged(tmp_path):
    import pytest

    from pareto import read_experiment

    for rep, value in ((1, "0.2"), (2, "0.4")):
        d = tmp_path / "box" / f"rep-{rep}"
        d.mkdir(parents=True)
        (d / "summary.csv").write_text(f"doc_rep,query_rep,config,map\nraw,raw,default,{value}\n")
    host, n, (row,) = read_experiment(tmp_path)
    assert (host, n) == ("box", 2) and float(row["map"]) == pytest.approx(0.3)
