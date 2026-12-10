"""Experiment configuration: defaults, YAML loading, CLI overrides, grid expansion."""

import copy
import hashlib
import json
from itertools import product
from pathlib import Path

import yaml

from .strategies import STRATEGIES
DEFAULTS = {
    "name": None,
    "dataset": None,
    "output": "experiments/data",
    "docs": {
        "max_docs": None,
        "preprocess": "none",  # none | spacy
        "max_words": 50,  # only used with preprocess: spacy
        "title_weight": 2.0,
        "body_weight": 1.0,
    },
    # Pagefind ranking options; each value is a list and the grid is their
    # cartesian product. Empty means a single run with Pagefind's defaults.
    "ranking": {},
    "query": {
        "modes": ["isolated", "cached"],  # isolated: fresh page per query; cached: one session
        "limit": None,  # use only the first N queries
        "top_k": None,  # hydrate only the first K results per query
        "settle_s": 0.05,
        "strategy": "and",  # and | stopwords (see forkbench/strategies.py)
        "stopwords": None,  # path to a custom stopword file (whitespace separated)
        "min_term_length": 2,  # strategy stopwords: drop terms shorter than this
    },
    "eval": {"metrics": ["map", "ndcg"]},
}

MODES = {"isolated", "cached"}
PREPROCESS = {"none", "spacy"}
SHORT = {
    "termFrequency": "tf",
    "pageLength": "pl",
    "termSimilarity": "ts",
    "termSaturation": "sat",
}


class ConfigError(ValueError):
    pass


def _merge(base, override, path=""):
    for key, value in override.items():
        if key not in base:
            raise ConfigError(f"Unknown config key: {path}{key}")
        if isinstance(base[key], dict) and key != "ranking":
            if not isinstance(value, dict):
                raise ConfigError(f"{path}{key} must be a mapping")
            _merge(base[key], value, f"{path}{key}.")
        else:
            base[key] = value
    return base


def parse_override(text):
    """Turn 'a.b=1,2' into (['a', 'b'], [1, 2]); values are parsed as YAML."""
    if "=" not in text:
        raise ConfigError(f"Override must look like key=value, got: {text}")
    key, raw = text.split("=", 1)
    value = yaml.safe_load(f"[{raw}]") if "," in raw else yaml.safe_load(raw)
    return key.strip().split("."), value


def apply_override(data, text):
    keys, value = parse_override(text)
    node = data
    for key in keys[:-1]:
        node = node.setdefault(key, {})
        if not isinstance(node, dict):
            raise ConfigError(f"Cannot set {text}: {key} is not a mapping")
    node[keys[-1]] = value


def load_config(experiment_file=None, overrides=(), **flags):
    """Build a validated config from defaults < YAML file < flags < --set overrides."""
    data = {}
    if experiment_file:
        with open(experiment_file, encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        if not isinstance(data, dict):
            raise ConfigError(f"{experiment_file} must contain a mapping")
    for key, value in flags.items():
        if value is not None:
            data[key] = value
    for text in overrides:
        apply_override(data, text)

    cfg = _merge(copy.deepcopy(DEFAULTS), data)
    if not cfg["dataset"]:
        raise ConfigError("No dataset given (set `dataset:` or use --dataset)")
    if not cfg["name"]:
        cfg["name"] = cfg["dataset"].replace("/", "-")
    _validate(cfg)
    return cfg


def _validate(cfg):
    for section, key in (("query", "modes"), ("eval", "metrics")):
        if not isinstance(cfg[section][key], list):
            cfg[section][key] = [cfg[section][key]]
    modes = cfg["query"]["modes"]
    if cfg["query"]["strategy"] not in STRATEGIES:
        raise ConfigError(f"query.strategy must be one of {list(STRATEGIES)}")
    if not modes or not set(modes) <= MODES:
        raise ConfigError(f"query.modes must be a non-empty subset of {sorted(MODES)}")
    if cfg["docs"]["preprocess"] not in PREPROCESS:
        raise ConfigError(f"docs.preprocess must be one of {sorted(PREPROCESS)}")
    for key, values in cfg["ranking"].items():
        if not isinstance(values, list):
            cfg["ranking"][key] = values = [values]
        if not values:
            raise ConfigError(f"ranking.{key} must not be empty")
    metrics = cfg["eval"]["metrics"]
    if not isinstance(metrics, list) or not metrics:
        raise ConfigError("eval.metrics must be a non-empty list")


def ranking_grid(cfg):
    """Cartesian product of all ranking parameters as a list of dicts."""
    keys = list(cfg["ranking"])
    return [dict(zip(keys, vals)) for vals in product(*cfg["ranking"].values())]


def ranking_name(ranking):
    if not ranking:
        return "default"
    return "_".join(f"{SHORT.get(k, k)}{v}" for k, v in ranking.items())


def digest(*parts):
    blob = json.dumps(parts, sort_keys=True, default=str)
    return hashlib.sha1(blob.encode()).hexdigest()[:12]


def index_hash(cfg):
    return digest(cfg["dataset"], cfg["docs"])


def query_hash(cfg, ranking):
    q = {k: v for k, v in cfg["query"].items() if k != "settle_s"}
    return digest(index_hash(cfg), ranking, q)


def run_dir(cfg):
    return Path(cfg["output"]) / cfg["name"]
