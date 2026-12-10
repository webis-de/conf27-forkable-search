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
