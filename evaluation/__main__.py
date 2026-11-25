"""Materialize fixtures, run a local baseline, score predictions, or prepare review rows."""

import argparse
import json
import os
from dataclasses import asdict
from io import BytesIO
from pathlib import Path
from time import perf_counter

from evaluation.corpus import documents, evidence_manifest, write_corpus
from evaluation.metrics import evaluate


DEFAULT_DATASET = Path(__file__).with_name("dataset.jsonl")


def read_jsonl(path):
    with Path(path).open(encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def write_jsonl(path, rows):
    with Path(path).open("x", encoding="utf-8") as file:
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n")


def local_predictions(dataset):
    """Evaluate the unchanged retrieval settings and an already-present Ollama model."""
    os.environ["PYTHON_DOTENV_DISABLED"] = "1"
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    from core.generator import query_answer_result
    from core.knowledge_base import ingest_documents

    ingest_documents([(BytesIO(content), name) for name, content in documents().items()])
    for item in dataset:
        start = perf_counter()
        result = query_answer_result(item["question"], model_choice="ollama")
        elapsed = (perf_counter() - start) * 1000
        yield {
            "query_id": item["query_id"], "status": result.status, "answer": result.answer,
            "error_code": result.error_code,
            "candidate_evidence": [asdict(evidence) for evidence in result.candidate_evidence],
            "sources": [{**asdict(citation.evidence), "quote": citation.quote}
                        for citation in result.citations],
            "citation_checks": [asdict(check) for check in result.citation_checks],
            "latency_ms": elapsed,
        }


def review_rows(dataset, predictions):
    by_id = {item["query_id"]: item for item in predictions}
    if len(by_id) != len(predictions) or by_id.keys() != {item["query_id"] for item in dataset}:
        raise ValueError("Review input must contain exactly one prediction per query")
    for item in dataset:
        row = by_id[item["query_id"]]
        yield {
            "query_id": item["query_id"], "question": item["question"], "key_facts": item["key_facts"],
            "answerable": item["answerable"], "answer": row["answer"], "status": row["status"],
            "sources": row["sources"], "reviewer": None, "answer_faithfulness": None,
            "claim_reviews": [],
            "claim_review_schema": {
                "claim": "split the answer into individual factual statements",
                "evidence_ids": [],
                "support": "supported | partial | unsupported | contradicted | not_applicable",
                "notes": "",
            },
        }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("corpus").add_argument("directory", type=Path)
    commands.add_parser("run-local").add_argument("output", type=Path)
    score = commands.add_parser("score")
    score.add_argument("predictions", type=Path)
    score.add_argument("--k", type=int, default=5)
    review = commands.add_parser("review")
    review.add_argument("predictions", type=Path)
    review.add_argument("output", type=Path)
    args = parser.parse_args(argv)

    if args.command == "corpus":
        write_corpus(args.directory)
        return
    dataset = read_jsonl(args.dataset)
    if args.command == "run-local":
        write_jsonl(args.output, local_predictions(dataset))
        return
    predictions = read_jsonl(args.predictions)
    if args.command == "score":
        manifest = {item.evidence_id: item for item in evidence_manifest().values()}
        print(json.dumps(evaluate(dataset, predictions, manifest, args.k), ensure_ascii=False, indent=2))
    else:
        write_jsonl(args.output, review_rows(dataset, predictions))


if __name__ == "__main__":
    main()
