"""Prepares a teaching-ir course directory for a subcorpus, and exports the judged result as a TIRA dataset.

  python3 scripts/tira_dataset.py prepare NAME  # data/subcorpora/NAME.jsonl -> data/courses/NAME/
  python3 scripts/tira_dataset.py build   NAME  # data/courses/NAME/ -> data/tira/wikipedia-NAME/ (recipes*: data/tira/NAME/)

Between the two steps, the teaching-ir tools (run-retrieval, pool-agent-documents, agent_judge_helper.py)
produce the runs, the pool, and qrels-agent.txt; see docs/build-test-collections.md.
Standard library only.
"""
import gzip
import json
import sys
import xml.etree.ElementTree as ET
from html import escape
from pathlib import Path


def read_jsonl(path):
    with open(path) as f:
        return [json.loads(line) for line in f if line.strip()]


def prepare(name):
    course = Path("data/courses") / name
    (course / "documents" / name).mkdir(parents=True, exist_ok=True)
    with open(course / "documents" / name / "documents.jsonl", "w") as f:
        for d in read_jsonl(Path("data/subcorpora") / f"{name}.jsonl"):
            f.write(json.dumps(dict(docno=d["id"], url=d["url"], title=d["title"], text=d["text"]), ensure_ascii=False) + "\n")
    # one topics file serves as student and agent topics, so the agent runs are the course runs
    config = {"course-name": name, "topics": "topics.xml", "agent-topics": "topics.xml", "agent-runs": "retrieval/runs"}
    (course / "config.json").write_text(json.dumps(config, indent=4) + "\n")
    print(f"prepared {course}; write the 25 topics to {course / 'topics.xml'}")


def build(name):
    course = Path("data/courses") / name
    out = Path("data/tira") / (name if name.startswith("recipes") else f"wikipedia-{name}")
    out.mkdir(parents=True, exist_ok=True)
    topics = []
    for t in ET.parse(course / "topics.xml").getroot().iter("topic"):
        g = lambda tag: (t.findtext(tag) or "").strip()
        topics.append(dict(qid=t.get("number"), title=g("title"), description=g("description"), narrative=g("narrative")))
    with gzip.open(out / "corpus.jsonl.gz", "wt") as f:
        for d in read_jsonl(course / "documents" / name / "documents.jsonl"):
            f.write(json.dumps(dict(docno=d["docno"], text=f"{d['title']}\n\n{d['text']}"), ensure_ascii=False) + "\n")
    with open(out / "queries.jsonl", "w") as f:
        for t in topics:
            q = dict(qid=t["qid"], query=t["title"])
            f.write(json.dumps(dict(q, original_query=q)) + "\n")
    xml = ["<topics>"]
    for t in topics:
        xml.append(
            f' <topic number="{t["qid"]}">\n  <query>\n   {escape(t["title"])}\n  </query>\n  <original_query>\n'
            f"   <query_id>\n     {t['qid']}\n   </query_id>  <description>{escape(t['description'])}</description>\n"
            f"  <narrative>{escape(t['narrative'])}</narrative>\n\n   <text>\n     {escape(t['title'])}\n   </text>\n"
            "  </original_query>\n </topic>"
        )
    xml.append("</topics>")
    (out / "queries.xml").write_text("\n".join(xml) + "\n")
    (out / "qrels.txt").write_text((course / "qrels-agent.txt").read_text())
    # same layout and front matter as ir-ws26-student-topics; the baseline is the one of the example
    (out / "README.md").write_text(
        "---\nconfigs:\n- config_name: inputs\n  data_files:\n  - split: train\n    path: [\"corpus.jsonl.gz\", \"queries.jsonl\"]\n"
        "- config_name: truths\n  data_files:\n  - split: train\n    path: [\"qrels.txt\", \"queries.jsonl\"]\n\n"
        "tira_configs:\n  resolve_inputs_to: \".\"\n  resolve_truths_to: \".\"\n  default_upload_name: run.txt\n"
        "  baseline:\n    link: https://github.com/OpenWebSearch/wows-code/tree/main/ir-lab-wise-26/pyterrier-baseline\n"
        "    command: /run-pyterrier.py --dataset $inputDataset --output $outputDir\n"
        "    format:\n      name: [\"run.txt\", \"run-with-metadata\", \"lightning-ir-document-embeddings\", \"lightning-ir-query-embeddings\"]\n"
        "  input_format:\n    name: \"lsr-benchmark-inputs\"\n    config:\n      max_size_mb: 500\n"
        "  truth_format:\n    name: \"qrels.txt\"\n  evaluator:\n    measures: [\"nDCG@10\", \"P@10\"]\n---\n\n# Admin Section\n\n"
        f"```\ntira-cli dataset-submission --path {out.name} --task TBD --split train --dry-run\n```\n"
    )
    print(f"{len(topics)} topics -> {out}")


if __name__ == "__main__" and len(sys.argv) == 3 and sys.argv[1] in ("prepare", "build"):
    {"prepare": prepare, "build": build}[sys.argv[1]](sys.argv[2])
else:
    sys.exit(__doc__)
