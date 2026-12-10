import os
from pathlib import Path
import pyterrier as pt
import json


def run(set):
    cranfield = {
        "name" : 'cranfield',
        "data" : 'irds:cranfield',
        "field" : 'text'
    }
    nfcorpus = {
        "name" : 'nfcorpus',
        "data" : 'irds:nfcorpus/test',
        "field" : 'title'
    }
    argsme = {
        "name" : 'argsme',
        "data" : 'irds:argsme/2020-04-01/touche-2020-task-1',
        "field" : 'title'
    }
    datasets = {
        "cranfield" : cranfield,
        "argsme" : argsme,
        "nfcorpus" : nfcorpus
    }
    data = pt.get_dataset(datasets[set]["data"])
    field = datasets[set]["field"]
    data_idx_path = f'./indices/{set}_index/'
    data_idx_ref = indexing(data, data_idx_path)
    idx = pt.IndexFactory.of(data_idx_ref)
    print(idx.getCollectionStatistics().toString())

    #retrieve('BM25', set, data_idx_ref, '.', data.get_topics(field))
    #retrieve('TF_IDF', set, data_idx_ref, '.', data.get_topics(field))
    #retrieve('DPH', set, data_idx_ref, '.', data.get_topics(field))

    tfidf = pt.terrier.Retriever(data_idx_ref, wmodel="TF_IDF")
    bm25 = pt.terrier.Retriever(data_idx_ref, wmodel="BM25")
    dph = pt.terrier.Retriever(data_idx_ref, wmodel="DPH")

    print(eval(data, bm25, field))
    print(eval(data, tfidf, field))
    print(eval(data, dph, field))
    return

def retrieve(wmodel, dataset_name, index, output_dir, topics):
        output_dir = Path(output_dir)/f'{dataset_name}-{wmodel}'
        if not(output_dir/'run.txt.gz').is_file():
            model = pt.BatchRetrieve(index, wmodel=wmodel)
            runmodel = model(topics)
            pt.io.write_results(runmodel, output_dir/'run.txt.gz')
        return output_dir/'run.txt.gz'

def indexing(dataset, index_path):
    if not os.path.exists(index_path + "/index/data.properties"):
        data = formatDataset(dataset.irds_ref())
        indexer = pt.index.IterDictIndexer(index_path + "/index")
        indexer.index(data)

    return pt.IndexRef.of(str(Path(index_path + "/index/data.properties").absolute()))  

def eval(dataset, searchmodel, field):
    return pt.Experiment(
        [searchmodel],
        dataset.get_topics(field),
        dataset.get_qrels(),
        eval_metrics=["map", "ndcg"]  
    )

def formatDataset(dataset):
    docs = []
    for doc in dataset.docs_iter():
        docs.append({
        "docno": doc.doc_id,
        "text": doc.default_text()
    })
    return docs

def save_ir_dataset_as_json(dataset, filename, out_dir="data"):
    os.makedirs(out_dir, exist_ok=True)

    output_path = os.path.join(out_dir, filename)

    docs = []
    for doc in dataset.docs_iter():
        docs.append({
            "docno": doc.doc_id,
            "text": doc.default_text()
        })

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(docs, f, ensure_ascii=False, indent=2)

def main():
    run("cranfield")
    
if __name__ == "__main__":
    main()
 