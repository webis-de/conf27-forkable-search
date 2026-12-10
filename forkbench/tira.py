"""TIRA downloads happen on the host, where the user is authenticated; the container only reads local files."""

import os
import shutil
from pathlib import Path

PREFIX = "lsr-benchmark/"
FILES = {"corpus.jsonl.gz": False, "queries.jsonl": False, "qrels.txt": True}  # file -> from the truth dataset


class TiraError(Exception):
    pass


def dataset_id(cfg):
    """The TIRA dataset id of an lsr-benchmark experiment, otherwise None."""
    name = cfg["dataset"]
    return name[len(PREFIX):] if name.startswith(PREFIX) else None


def local_dir(cfg):
    """Where the dataset is materialized for the container: <output>/.datasets/<id>."""
    return Path(cfg["output"]) / ".datasets" / dataset_id(cfg)


def is_materialized(cfg):
    path = local_dir(cfg)
    return all((path / name).is_file() for name in FILES)


def _link_or_copy(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".tmp")
    tmp.unlink(missing_ok=True)
    try:
        os.link(src, tmp)
    except OSError:
        shutil.copyfile(src, tmp)
    tmp.replace(dst)


def materialize(cfg, log=print, client=None):
    """Download an lsr-benchmark dataset with the host's TIRA client; no-op for other datasets or if present."""
    ds = dataset_id(cfg)
    if ds is None or is_materialized(cfg):
        return
    if client is None:
        try:
            from tira.rest_api_client import Client
        except ImportError:
            raise TiraError("The TIRA client is required on the host to download lsr-benchmark datasets: pip install tira")
        client = Client()
    log(f"[tira] downloading {ds}")
    try:
        sources = {truth: Path(client.download_dataset(task=None, dataset=ds, truth_dataset=truth)) for truth in (False, True)}
    except Exception as e:
        raise TiraError(f"Could not download {ds} from TIRA (are you logged in with `tira-cli login`?): {e}")
    for name, truth in FILES.items():
        src = sources[truth] / name
        if not src.is_file():
            raise TiraError(f"{src} is missing in the TIRA download of {ds}")
        _link_or_copy(src, local_dir(cfg) / name)
