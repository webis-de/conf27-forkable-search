import os
import sys
import shutil
import ir_datasets
import spacy

nlp = spacy.load("en_core_web_sm")

DATASET = sys.argv[1] if len(sys.argv) > 1 else None
MAX_DOCS = 200000   # <-- alles darueber - hohes risiko eines crashs

if DATASET is None:
    print("No dataset provided")
    sys.exit(1)

script_dir = os.path.dirname(os.path.abspath(__file__))
output_dir = os.path.join(script_dir, "dist")

os.makedirs(output_dir, exist_ok=True)

for entry in os.listdir(output_dir):
    entry_path = os.path.join(output_dir, entry)
    if os.path.isdir(entry_path):
        shutil.rmtree(entry_path)
    else:
        os.remove(entry_path)

def reset_eval_files():
    for file in ["queries.txt", "qrels.txt", "run.txt"]:
        if os.path.exists(file):
            os.remove(file)
    print("Old evaluation files removed")

def get_query_text(q):
    if hasattr(q, "text") and q.text:
        return q.text
    if hasattr(q, "title") and q.title:
        return q.title
    if hasattr(q, "description") and q.description:
        return q.description
    if hasattr(q, "narrative") and q.narrative:
        return q.narrative
    return ""

def collect_sampled_doc_ids(dataset):
    sampled = set()
    count = 0

    for doc in dataset.docs_iter():
        sampled.add(doc.doc_id)
        count += 1

        if MAX_DOCS is not None and count >= MAX_DOCS:
            break

    print(f"Sampled {len(sampled)} documents")
    return sampled

def save_html_preprocessed(dataset, sampled_ids):
    amount = 0

    for doc in dataset.docs_iter():
        if doc.doc_id not in sampled_ids:
            continue

        docno = doc.doc_id
        text = doc.default_text()
        
        doc_spacy = nlp(text)

        filtered_tokens = [token.text for token in doc_spacy if token.is_alpha]

        # first 50 words
        processed_text = " ".join(filtered_tokens[:50])

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Document {docno}</title>
</head>
<body>
<h1 data-pagefind-weight="2.0">Document {docno}</h1>
<p data-pagefind-weight="1.0">{processed_text}</p>
</body>
</html>
"""

        with open(f"{output_dir}/{docno}.html", "w", encoding="utf-8") as f:
            f.write(html)

        amount += 1

    print(f"{amount} HTML files generated")

def save_html(dataset, sampled_ids):
    amount = 0

    for doc in dataset.docs_iter():
        if doc.doc_id not in sampled_ids:
            continue

        docno = doc.doc_id
        text = doc.default_text()

        html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<title>Document {docno}</title>
</head>
<body>
<h1 data-pagefind-weight="2.0">Document {docno}</h1>
<p data-pagefind-weight="1.0">{text}</p>
</body>
</html>
"""

        with open(f"{output_dir}/{docno}.html", "w", encoding="utf-8") as f:
            f.write(html)

        amount += 1

    print(f"{amount} HTML files generated")

def save_qrels(dataset, sampled_ids):
    valid_queries = set()
    count = 0

    with open("qrels.txt", "w", encoding="utf-8") as f:
        for qrel in dataset.qrels_iter():
            if qrel.doc_id not in sampled_ids:
                continue

            f.write(f"{qrel.query_id} 0 {qrel.doc_id} {qrel.relevance}\n")
            valid_queries.add(qrel.query_id)
            count += 1

    print(f"qrels.txt created ({count} entries)")
    return valid_queries

def save_queries(dataset, valid_queries):
    count = 0

    with open("queries.txt", "w", encoding="utf-8") as f:
        for q in dataset.queries_iter():
            if q.query_id not in valid_queries:
                continue

            text = get_query_text(q)
            f.write(f"{q.query_id} {text}\n")
            count += 1

    print(f"queries.txt created ({count} queries)")

def main():
    reset_eval_files()

    dataset = ir_datasets.load(DATASET)

    sampled_ids = collect_sampled_doc_ids(dataset)

    save_html(dataset, sampled_ids)
    valid_queries = save_qrels(dataset, sampled_ids)
    save_queries(dataset, valid_queries)

if __name__ == "__main__":
    main()