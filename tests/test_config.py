import pytest

from forkbench import config as C


def test_overrides_and_grid():
    cfg = C.load_config(
        None,
        ["ranking.pageLength=0.5,0.85", "ranking.termSaturation=1.0", "query.modes=cached"],
        dataset="cranfield",
    )
    grid = C.ranking_grid(cfg)
    assert len(grid) == 2
    assert cfg["query"]["modes"] == ["cached"]
    assert cfg["name"] == "cranfield"
    assert C.ranking_name(grid[0]) == "pl0.5_sat1.0"


def test_empty_ranking_is_single_default_config():
    cfg = C.load_config(None, [], dataset="nfcorpus/test")
    assert C.ranking_grid(cfg) == [{}]
    assert C.ranking_name({}) == "default"
    assert cfg["name"] == "nfcorpus-test"


def test_invalid_config_is_rejected():
    with pytest.raises(C.ConfigError):
        C.load_config(None, ["bogus=1"], dataset="cranfield")
    with pytest.raises(C.ConfigError):
        C.load_config(None, ["query.modes=nope"], dataset="cranfield")
    with pytest.raises(C.ConfigError):
        C.load_config(None, [])


def test_hashes_depend_on_the_right_inputs():
    a = C.load_config(None, [], dataset="cranfield")
    b = C.load_config(None, ["query.limit=3"], dataset="cranfield")
    c = C.load_config(None, ["docs.max_docs=10"], dataset="cranfield")
    assert C.index_hash(a) == C.index_hash(b)
    assert C.index_hash(a) != C.index_hash(c)
    assert C.query_hash(a, {}) != C.query_hash(b, {})
    assert C.query_hash(a, {"pageLength": 1}) != C.query_hash(a, {"pageLength": 2})


def test_query_strategy_validation_and_hash():
    with pytest.raises(C.ConfigError):
        C.load_config(None, ["query.strategy=nope"], dataset="cranfield")
    a = C.load_config(None, [], dataset="cranfield")
    b = C.load_config(None, ["query.strategy=stopwords"], dataset="cranfield")
    assert a["query"]["strategy"] == "and"
    assert C.query_hash(a, {}) != C.query_hash(b, {})
