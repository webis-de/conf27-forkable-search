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
    assert C.index_hash(a, "raw") == C.index_hash(b, "raw")
    assert C.index_hash(a, "raw") != C.index_hash(c, "raw")
    assert C.query_hash(a, "raw", "raw", {}) != C.query_hash(b, "raw", "raw", {})
    assert C.query_hash(a, "raw", "raw", {"pageLength": 1}) != C.query_hash(a, "raw", "raw", {"pageLength": 2})


def reps(*overrides):
    return C.load_config(None, list(overrides), dataset="cranfield")


def test_representations_default_to_raw_and_keep_their_order():
    cfg = reps("docs.representations.first=[{first: 5}]", "docs.representations.nostop=[stopwords]")
    assert [n for n, _ in C.doc_reps(cfg)] == ["first", "nostop"]  # overrides replace the default "raw"
    assert C.doc_reps(reps()) == [("raw", [])] and C.query_reps(reps()) == [("raw", [])]


def test_representation_steps_decide_which_hash_changes():
    a = reps("docs.representations.raw=[]", "docs.representations.nostop=[stopwords]",
             "query.representations.raw=[]", "query.representations.nostop=[stopwords]")
    assert C.index_hash(a, "raw") != C.index_hash(a, "nostop")
    assert C.query_hash(a, "raw", "raw", {}) != C.query_hash(a, "raw", "nostop", {})
    assert C.query_hash(a, "raw", "raw", {}) != C.query_hash(a, "nostop", "raw", {})
    # query representations do not change the index
    b = reps("docs.representations.raw=[]", "query.representations.nostop=[stopwords]")
    assert C.index_hash(a, "raw") == C.index_hash(b, "raw")


@pytest.mark.parametrize(
    "override",
    ["docs.representations.x=[bogus]", "query.representations.x=[{first: abc}]",
     "docs.representations.x=stopwords", "docs.representations.bad/name=[]", "query.representations={}"],
)
def test_invalid_representations_are_rejected(override):
    with pytest.raises(C.ConfigError):
        reps(override)


def test_matrix_expands_to_all_combinations_in_step_order():
    cfg = reps("docs.matrix.stopwords=false,true", "docs.matrix.first=null,10")
    assert dict(C.doc_reps(cfg)) == {
        "raw": [],
        "first10": [{"first": 10}],
        "nostop": ["stopwords"],
        "nostop-first10": ["stopwords", {"first": 10}],
    }


def test_matrix_replaces_the_default_and_merges_with_explicit_representations():
    cfg = reps("query.matrix.min_length=2,3", "query.representations.extra=[lowercase]")
    assert [n for n, _ in C.query_reps(cfg)] == ["extra", "min2", "min3"]


def test_matrix_rejects_bad_input():
    with pytest.raises(C.ConfigError):
        C.expand_matrix({})
    with pytest.raises(C.ConfigError):
        reps("docs.matrix.bogus=1,2")


def test_docs_sample_defaults_and_validation():
    assert C.load_config(None, ["docs.sample.size=10"], dataset="cranfield")["docs"]["sample"] == {
        "size": 10, "seed": 42, "judged_share": 0.5, "min_relevant": 0}
    for bad in ("docs.sample.judged_share=2", "docs.sample.size=0"):
        with pytest.raises(C.ConfigError):
            C.load_config(None, ["docs.sample.size=5", bad], dataset="cranfield")
    with pytest.raises(C.ConfigError):
        C.load_config(None, ["docs.sample.seed=1"], dataset="cranfield")
