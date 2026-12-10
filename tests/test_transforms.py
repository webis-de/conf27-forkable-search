import pytest

from forkbench import transforms as T


def run(steps, text):
    return T.make_pipeline(steps)(text)


def test_no_steps_keeps_the_text_untouched():
    assert run([], "A  text\twith   odd spacing") == "A  text\twith   odd spacing"


def test_steps_apply_in_order():
    text = "the quick brown fox jumps over the lazy dog"
    assert run(["stopwords", {"first": 3}], text) == "quick brown fox"
    assert run([{"first": 3}, "stopwords"], text) == "quick brown"


def test_punctuation_and_length_filters():
    text = "What similarity laws must be obeyed , x ( 1 ) ?"
    steps = ["strip_punct", "stopwords", {"min_length": 2}]
    assert run(steps, text) == "similarity laws obeyed"
    assert run(["lowercase"], "ABC Def") == "abc def"


def test_stopwords_ignore_case_and_surrounding_punctuation():
    assert run(["stopwords"], "The, (and) ferrofluid.") == "ferrofluid."


def test_custom_stopword_list(tmp_path):
    path = tmp_path / "words.txt"
    path.write_text("foo Bar")
    assert run([{"stopwords": str(path)}], "foo bar baz the") == "baz the"


def test_query_pipeline_never_returns_an_empty_query():
    assert T.make_query_pipeline(["stopwords"])("what is the") == "what is the"
    assert T.make_pipeline(["stopwords"])("what is the") == ""


@pytest.mark.parametrize(
    "step",
    ["nope", {"first": "x"}, {"first": -1}, {"first": True}, {"a": 1, "b": 2}, 5, {"min_length": None}],
)
def test_invalid_steps_are_rejected(step):
    with pytest.raises(T.TransformError):
        T.make_pipeline([step])
