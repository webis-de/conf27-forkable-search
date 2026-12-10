from forkbench.config import load_config
from forkbench.strategies import make_rewriter


def rewriter(*overrides):
    return make_rewriter(load_config(None, list(overrides), dataset="cranfield")["query"])


def test_and_keeps_query_unchanged():
    q = "what similarity laws must be obeyed ."
    assert rewriter()(q) == q


def test_stopwords_drops_stopwords_punctuation_and_short_terms():
    rw = rewriter("query.strategy=stopwords")
    assert rw("what similarity laws must be obeyed when constructing aeroelastic models of heated high speed aircraft .") == (
        "similarity laws obeyed constructing aeroelastic models heated high speed aircraft"
    )
    assert rw("is x a ferrofluid") == "ferrofluid"


def test_stopwords_never_returns_empty_query():
    assert rewriter("query.strategy=stopwords")("what is the") == "what is the"
