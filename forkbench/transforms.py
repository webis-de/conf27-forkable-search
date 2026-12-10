"""Text transformations for document and query representations.

A representation is an ordered list of steps that is applied to the whitespace-separated
terms of a text, for example `[strip_punct, stopwords, {first: 50}]`. The same steps are
available for documents (what gets indexed) and queries (what gets searched).

  lowercase           lowercase all terms
  strip_punct         remove leading/trailing punctuation, drop terms that become empty
  stopwords           drop stopwords (optional argument: path to a whitespace separated word list)
  min_length: n       drop terms shorter than n characters
  first: n            keep only the first n terms

The order matters: [stopwords, {first: 50}] keeps 50 content terms,
[{first: 50}, stopwords] removes stopwords from the first 50 terms.
"""

import re
from pathlib import Path

# Standard English stopword list (NLTK-style, plus a few question words).
STOPWORDS = frozenset(
    """
    a about above after again against all am an and any are aren't as at be because been
    before being below between both but by can can't cannot could couldn't did didn't do
    does doesn't doing don't down during each few for from further had hadn't has hasn't
    have haven't having he he'd he'll he's her here here's hers herself him himself his how
    how's i i'd i'll i'm i've if in into is isn't it it's its itself let's me more most
    mustn't my myself no nor not of off on once only or other ought our ours ourselves out
    over own same shan't she she'd she'll she's should shouldn't so some such than that
    that's the their theirs them themselves then there there's these they they'd they'll
    they're they've this those through to too under until up very was wasn't we we'd we'll
    we're we've were weren't what what's when when's where where's which while who who's
    whom why why's with won't would wouldn't you you'd you'll you're you've your yours
    yourself yourselves
    also may might must shall will etc via
    """.split()
)

_EDGE_PUNCT = re.compile(r"^\W+|\W+$")


class TransformError(ValueError):
    pass


def load_stopwords(path=None):
    if not path:
        return STOPWORDS
    words = Path(path).read_text(encoding="utf-8").split()
    return frozenset(w.lower() for w in words)


def _core(term):
    return _EDGE_PUNCT.sub("", term)


def _lowercase(_):
    return lambda terms: [t.lower() for t in terms]


def _strip_punct(_):
    return lambda terms: [c for c in map(_core, terms) if c]


def _stopwords(path):
    words = load_stopwords(path)
    return lambda terms: [t for t in terms if _core(t).lower() not in words]


def _min_length(n):
    return lambda terms: [t for t in terms if len(t) >= n]


def _first(n):
    return lambda terms: terms[:n]


STEPS = {
    "lowercase": _lowercase,
    "strip_punct": _strip_punct,
    "stopwords": _stopwords,
    "min_length": _min_length,
    "first": _first,
}
NEEDS_NUMBER = {"min_length", "first"}


def _parse_step(step):
    if isinstance(step, str):
        name, arg = step, None
    elif isinstance(step, dict) and len(step) == 1:
        (name, arg), = step.items()
    else:
        raise TransformError(f"A step must be a name or a single-entry mapping, got: {step!r}")
    if name not in STEPS:
        raise TransformError(f"Unknown step '{name}', choose from {sorted(STEPS)}")
    if name in NEEDS_NUMBER and (isinstance(arg, bool) or not isinstance(arg, int) or arg < 0):
        raise TransformError(f"Step '{name}' needs a non-negative integer, e.g. {{{name}: 10}}")
    return name, arg


def make_pipeline(steps):
    """Return a function mapping a text to its transformed text (identity for no steps)."""
    funcs = [STEPS[name](arg) for name, arg in map(_parse_step, steps or [])]
    if not funcs:
        return lambda text: text

    def run(text):
        terms = text.split()
        for func in funcs:
            terms = func(terms)
        return " ".join(terms)

    return run


def make_query_pipeline(steps):
    """Like make_pipeline, but never returns an empty query: falls back to the original text."""
    pipeline = make_pipeline(steps)
    return lambda text: pipeline(text) or text
