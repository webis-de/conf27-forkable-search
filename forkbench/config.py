"""Experiment configuration: defaults, YAML loading, CLI overrides, grid expansion."""

import copy
import hashlib
import json
import os
import re
import socket
from itertools import product
from pathlib import Path

import yaml

from .transforms import TransformError, make_pipeline

DEFAULTS = {
    "name": None,
    "dataset": None,
    "output": "experiments/data",
    "host": None,  # names this machine in the results; default: $FORKBENCH_HOST or the hostname
    "repetitions": 1,  # complete query runs per host, each in its own rep-N directory
    "sites": "experiments/sites",  # generated sites + Pagefind indexes, shared by experiments
    "docs": {
        "max_docs": None,
        # nested, seeded subset of the corpus: {size, seed, judged_share, min_relevant}; see datasets.sample_doc_ids
        "sample": None,
        "title_weight": 2.0,
        "body_weight": 1.0,
        # name -> list of transform steps (see forkbench/transforms.py); each one gets its own index
        "representations": {"raw": []},
    },
    # Pagefind ranking options; each value is a list and the grid is their
    # cartesian product. Empty means a single run with Pagefind's defaults.
    "ranking": {},
    "query": {
        "modes": ["isolated", "cached"],  # isolated: fresh page per query; cached: one session
        "limit": None,  # use only the first N queries
        "top_k": None,  # hydrate only the first K results per query
        "settle_s": 0.05,
        # name -> list of transform steps applied to the query text before searching
        "representations": {"raw": []},
    },
    # restrict_qrels: score only against judged documents that are part of the (sampled) index
    "eval": {"metrics": ["map", "ndcg"], "restrict_qrels": False},
}

MODES = {"isolated", "cached"}
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
OPEN_MAPPINGS = ("ranking", "representations")
SHORT = {
    "termFrequency": "tf",
    "pageLength": "pl",
    "termSimilarity": "ts",
    "termSaturation": "sat",
}


ABBREVIATIONS = {"lowercase": "lower", "strip_punct": "strip", "stopwords": "nostop", "min_length": "min", "first": "first"}


class ConfigError(ValueError):
    pass


def expand_matrix(matrix):
    """Expand {step: [values]} into (name, steps) for every combination of values.

    The steps keep the order of the keys. A value of null/false skips the step, true uses it without
    argument, anything else is its argument: {first: [10, null], stopwords: [false, true]} gives
    raw, nostop, first10 and first10-nostop. Names join the parts with "-"; no steps is "raw".
    """
    if not isinstance(matrix, dict) or not matrix:
        raise ConfigError("matrix must be a mapping step -> list of values")
    keys = list(matrix)
    values = [v if isinstance(v, list) else [v] for v in matrix.values()]
    expanded = []
    for combo in product(*values):
        steps, parts = [], []
        for key, value in zip(keys, combo):
            if value is None or value is False:
                continue
            short = ABBREVIATIONS.get(key, key)
            if value is True:
                steps.append(key)
                parts.append(short)
            else:
                steps.append({key: value})
                parts.append(short + (Path(value).stem if isinstance(value, str) else str(value)))
        expanded.append(("-".join(parts) or "raw", steps))
    return expanded


def _expand_matrices(data):
    """Merge `docs.matrix` / `query.matrix` into the representations of that section (explicit ones win).

    Without explicit representations the default `raw` is not added; the matrix defines all of them."""
    for section in ("docs", "query"):
        node = data.get(section)
        if not isinstance(node, dict) or "matrix" not in node:
            continue
        reps = dict(node.get("representations") or {})
        for name, steps in expand_matrix(node.pop("matrix")):
            reps.setdefault(name, steps)
        node["representations"] = reps


def _merge(base, override, path=""):
    for key, value in override.items():
        if key not in base:
            raise ConfigError(f"Unknown config key: {path}{key}")
        if isinstance(base[key], dict) and key not in OPEN_MAPPINGS:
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

    _expand_matrices(data)
    cfg = _merge(copy.deepcopy(DEFAULTS), data)
    if not cfg["dataset"]:
        raise ConfigError("No dataset given (set `dataset:` or use --dataset)")
    if not cfg["name"]:
        cfg["name"] = cfg["dataset"].replace("/", "-")
    _validate(cfg)
    return cfg


def host_name(value=None):
    """A directory-safe name for this machine; inside Docker the host's name is passed via FORKBENCH_HOST."""
    name = value or os.environ.get("FORKBENCH_HOST") or socket.gethostname() or "localhost"
    return re.sub(r"^[^A-Za-z0-9]+", "", re.sub(r"[^A-Za-z0-9._-]+", "-", str(name))) or "localhost"


def _validate(cfg):
    cfg["host"] = host_name(cfg["host"])
    if isinstance(cfg["repetitions"], bool) or not isinstance(cfg["repetitions"], int) or cfg["repetitions"] < 1:
        raise ConfigError("repetitions must be a positive integer")
    for section, key in (("query", "modes"), ("eval", "metrics")):
        if not isinstance(cfg[section][key], list):
            cfg[section][key] = [cfg[section][key]]
    modes = cfg["query"]["modes"]
    if not modes or not set(modes) <= MODES:
        raise ConfigError(f"query.modes must be a non-empty subset of {sorted(MODES)}")
    _validate_sample(cfg["docs"])
    for section in ("docs", "query"):
        _validate_representations(section, cfg[section])
    for key, values in cfg["ranking"].items():
        if not isinstance(values, list):
            cfg["ranking"][key] = values = [values]
        if not values:
            raise ConfigError(f"ranking.{key} must not be empty")
    metrics = cfg["eval"]["metrics"]
    if not isinstance(metrics, list) or not metrics:
        raise ConfigError("eval.metrics must be a non-empty list")


def _validate_sample(docs):
    sample = docs["sample"]
    if sample is None:
        return
    if not isinstance(sample, dict) or not set(sample) <= {"size", "seed", "judged_share", "min_relevant"} or "size" not in sample:
        raise ConfigError("docs.sample must be a mapping with size and optionally seed and judged_share")
    sample.setdefault("seed", 42)
    sample.setdefault("judged_share", 0.5)
    sample.setdefault("min_relevant", 0)
    if isinstance(sample["min_relevant"], bool) or not isinstance(sample["min_relevant"], int) or sample["min_relevant"] < 0:
        raise ConfigError("docs.sample.min_relevant must be a non-negative integer")
    if isinstance(sample["size"], bool) or not isinstance(sample["size"], int) or sample["size"] < 1:
        raise ConfigError("docs.sample.size must be a positive integer")
    if not isinstance(sample["judged_share"], (int, float)) or not 0 <= sample["judged_share"] <= 1:
        raise ConfigError("docs.sample.judged_share must be between 0 and 1")


def _validate_representations(section, node):
    reps = node["representations"]
    if not isinstance(reps, dict) or not reps:
        raise ConfigError(f"{section}.representations must be a non-empty mapping name -> steps")
    for name in list(reps):
        if not NAME.match(str(name)):
            raise ConfigError(f"{section}.representations: invalid name '{name}' (use letters, digits, . _ -)")
        steps = reps[name] = [] if reps[name] is None else reps[name]
        if not isinstance(steps, list):
            raise ConfigError(f"{section}.representations.{name} must be a list of steps")
        try:
            make_pipeline(steps)
        except (TransformError, OSError) as e:
            raise ConfigError(f"{section}.representations.{name}: {e}")


def doc_reps(cfg):
    return list(cfg["docs"]["representations"].items())


def query_reps(cfg):
    return list(cfg["query"]["representations"].items())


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


def index_hash(cfg, doc_rep):
    docs = {k: v for k, v in cfg["docs"].items() if k != "representations"}
    return digest(cfg["dataset"], docs, cfg["docs"]["representations"][doc_rep])


def query_hash(cfg, doc_rep, query_rep, ranking):
    q = {k: v for k, v in cfg["query"].items() if k not in ("settle_s", "representations")}
    return digest(index_hash(cfg, doc_rep), cfg["query"]["representations"][query_rep], ranking, q)


def run_dir(cfg):
    return Path(cfg["output"]) / cfg["name"]


def sample_dir(cfg):
    """The persisted document ids and qrels of a sampled corpus: <output>/<name>/sample."""
    return run_dir(cfg) / "sample"


def rep_dir(cfg, repetition=1):
    """Results of one repetition on this host: <output>/<name>/<host>/rep-<N>."""
    return run_dir(cfg) / cfg["host"] / f"rep-{repetition}"


def existing_reps(cfg):
    """Numbers of the repetitions that have a directory on this host."""
    host_dir = run_dir(cfg) / cfg["host"]
    return sorted(int(p.name[4:]) for p in host_dir.glob("rep-*") if p.is_dir() and p.name[4:].isdigit())


def site_dir(cfg, doc_rep):
    """Where the site of a document representation lives; the hash makes it shared by identical setups."""
    slug = cfg["dataset"].replace("/", "-")
    return Path(cfg["sites"]) / slug / f"{doc_rep}-{index_hash(cfg, doc_rep)[:8]}" / "site"
