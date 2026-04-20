import ir_datasets

datasets = [
    "cranfield",
    "nfcorpus/test",
    "beir/fiqa/test",
    "antique/test"
]

for name in datasets:
    print(f"Loading {name} ...")
    dataset = ir_datasets.load(name)

    for _ in dataset.docs_iter():
        break

    if dataset.has_queries():
        for _ in dataset.queries_iter():
            break

    if dataset.has_qrels():
        for _ in dataset.qrels_iter():
            break

print("Datasets cached successfully.")