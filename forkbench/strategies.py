"""Query rewriting strategies applied before a query is sent to Pagefind.

Pagefind only returns pages that contain *all* query terms, so long natural
language queries often match nothing. Strategies change the text we search for:

  and        send the query unchanged (Pagefind's native behaviour)
  stopwords  drop stopwords, punctuation and very short terms first
"""

import re
from pathlib import Path

STRATEGIES = ("and", "stopwords")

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

_TOKEN = re.compile(r"\w+(?:['’]\w+)*", re.UNICODE)


def load_stopwords(path=None):
    if not path:
        return STOPWORDS
    words = Path(path).read_text(encoding="utf-8").split()
    return frozenset(w.lower() for w in words)


def filter_terms(text, stopwords, min_length):
    """Keep terms that are neither stopwords nor shorter than min_length."""
    terms = _TOKEN.findall(text)
    kept = [t for t in terms if t.lower() not in stopwords and len(t) >= min_length]
    # never send an empty query: fall back to the plain terms
    return " ".join(kept or terms)


def make_rewriter(qcfg):
    """Return a function mapping the original query text to the text to search for."""
    strategy = qcfg["strategy"]
    if strategy == "and":
        return lambda text: text
    if strategy == "stopwords":
        stopwords = load_stopwords(qcfg["stopwords"])
        min_length = qcfg["min_term_length"]
        return lambda text: filter_terms(text, stopwords, min_length)
    raise ValueError(f"Unknown query strategy: {strategy}")
