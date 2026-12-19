---
configs:
- config_name: inputs
  data_files:
  - split: train
    path: ["corpus.jsonl.gz", "queries.jsonl"]
- config_name: truths
  data_files:
  - split: train
    path: ["qrels.txt", "queries.jsonl"]

tira_configs:
  resolve_inputs_to: "."
  resolve_truths_to: "."
  default_upload_name: run.txt
  baseline:
    link: https://github.com/OpenWebSearch/wows-code/tree/main/ir-lab-wise-26/pyterrier-baseline
    command: /run-pyterrier.py --dataset $inputDataset --output $outputDir
    format:
      name: ["run.txt", "run-with-metadata", "lightning-ir-document-embeddings", "lightning-ir-query-embeddings"]
  input_format:
    name: "lsr-benchmark-inputs"
    config:
      max_size_mb: 500
  truth_format:
    name: "qrels.txt"
  evaluator:
    measures: ["nDCG@10", "P@10"]
---

# Admin Section

```
tira-cli dataset-submission --path wikipedia-information-retrieval --task TBD --split train --dry-run
```
