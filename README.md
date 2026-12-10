# Code for the Paper on "Forkable Search Engines" (Under Review)

[![tests](https://github.com/webis-de/conf27-forkable-search/actions/workflows/tests.yml/badge.svg)](https://github.com/webis-de/conf27-forkable-search/actions/workflows/tests.yml)
[![coverage](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/webis-de/conf27-forkable-search/badges/coverage.json)](https://github.com/webis-de/conf27-forkable-search/actions/workflows/tests.yml)

**Attention:** The paper associated to this repository is currently under review.

The repository is organized as follows:

| Path | Content |
|---|---|
| `forkbench/` | An CLI to run the efficiency/effectiveness experiments reported in the paper |
| `experiments/` | Experiment definitions , data, etc. |
| `analysis/` | Standalone analysis scripts |
| `tests/` | Unit tests (run in CI, with coverage) |

## Installation

The CLI `forkbench` that we use to run our experiments can be installed via:

```
pip3 install -e .
```

Please next check that everything is available on your machine via:

```
forkbench verify-installation
```

This requires Docker to build an image with Pagefind and headless Chromium and tests all components.

## Usage

Run an experiment via (see [experiments/README.md](experiments/README.md) for details):

```
forkbench run experiments/cranfield.yaml
```

To serve a search engine for a given experiment, run:

```
forkbench serve experiments/data/cranfield
```

## Run Tests

```
docker run --rm --entrypoint python3 -v "$PWD:/work" -w /work forkbench \
    -m pytest --cov=forkbench --cov-report=term-missing
```
