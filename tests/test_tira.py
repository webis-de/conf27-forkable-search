from pathlib import Path

import pytest

from forkbench import config as C
from forkbench import tira


class FakeClient:
    def __init__(self, root):
        self.root, self.calls = root, []

    def download_dataset(self, task, dataset, truth_dataset):
        self.calls.append((dataset, truth_dataset))
        d = self.root / ("truth" if truth_dataset else "inputs")
        d.mkdir(exist_ok=True)
        for name in ("qrels.txt",) if truth_dataset else ("corpus.jsonl.gz", "queries.jsonl"):
            (d / name).write_text(name)
        return d


def cfg(tmp_path, dataset="lsr-benchmark/trec-18-web-20251008-test"):
    return C.load_config(None, [f"output={tmp_path / 'out'}"], dataset=dataset, name="t")


def test_materialize_collects_inputs_and_truth_in_one_directory(tmp_path):
    c, client = cfg(tmp_path), FakeClient(tmp_path)
    tira.materialize(c, log=lambda m: None, client=client)

    local = tira.local_dir(c)
    assert local == tmp_path / "out" / ".datasets" / "trec-18-web-20251008-test"
    assert sorted(p.name for p in local.iterdir()) == ["corpus.jsonl.gz", "qrels.txt", "queries.jsonl"]
    assert tira.is_materialized(c)

    tira.materialize(c, log=lambda m: None, client=client)  # cached
    assert len(client.calls) == 2


def test_other_datasets_are_not_downloaded(tmp_path):
    client = FakeClient(tmp_path)
    tira.materialize(cfg(tmp_path, "cranfield"), client=client)
    assert client.calls == []


def test_download_failure_is_reported(tmp_path):
    class Failing:
        def download_dataset(self, **kw):
            raise ValueError("private")

    with pytest.raises(tira.TiraError, match="tira-cli login"):
        tira.materialize(cfg(tmp_path), log=lambda m: None, client=Failing())
