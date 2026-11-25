"""Run a bounded smoke test against an Ollama service on loopback."""

import argparse
import json
import os
from pathlib import Path

import requests

from evaluation.__main__ import DEFAULT_DATASET, local_predictions, read_jsonl
from evaluation.corpus import evidence_manifest
from evaluation.metrics import evaluate


QUERY_IDS = ("q01", "q09", "q11")
OLLAMA_TAGS = "http://127.0.0.1:11434/api/tags"


def probe():
    try:
        with requests.Session() as session:
            session.trust_env = False
            response = session.get(OLLAMA_TAGS, timeout=3, allow_redirects=False)
            if response.status_code != 200:
                return [], f"HTTP {response.status_code}"
            models = response.json().get("models", [])
            return [item["name"] for item in models], None
    except (requests.RequestException, ValueError, AttributeError, KeyError, TypeError) as error:
        return [], f"{type(error).__name__}: {error}"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", help="Name of an already-installed local model")
    args = parser.parse_args(argv)
    rows = [item for item in read_jsonl(DEFAULT_DATASET) if item["query_id"] in QUERY_IDS]
    report = {"endpoint": OLLAMA_TAGS, "query_ids": list(QUERY_IDS), "generated_requests": 0,
              "predictions": [], "summary": None, "status": "blocked",
              "json_protocol_failure_rate": None}
    models, error = probe()
    model = args.model or (models[0] if len(models) == 1 else None)
    if error or model not in models:
        report["reason"] = error or "Select an installed local model with --model."
    else:
        os.environ["OLLAMA_MODEL_NAME"] = model
        try:
            predictions = list(local_predictions(rows))
        except Exception as failure:
            report["reason"] = type(failure).__name__
        else:
            manifest = {item.evidence_id: item for item in evidence_manifest().values()}
            report.update(status="measured", model=model, generated_requests=None,
                          predictions=predictions, summary=evaluate(rows, predictions, manifest))
            report["non_verified_answer_rate"] = sum(
                row["status"] in ("error", "unverified") for row in predictions
            ) / len(predictions)
            protocol_rows = [row for row in predictions if row["candidate_evidence"]
                             and row["error_code"] != "generation_error"]
            report["protocol_responses"] = len(protocol_rows)
            if protocol_rows:
                report["json_protocol_failure_rate"] = sum(
                    row["error_code"] == "invalid_json" for row in protocol_rows
                ) / len(protocol_rows)
                report["schema_failure_rate"] = sum(
                    row["error_code"] == "invalid_schema" for row in protocol_rows
                ) / len(protocol_rows)
    with args.output.open("x", encoding="utf-8") as file:
        json.dump(report, file, ensure_ascii=False, indent=2)
    print(report["status"])


if __name__ == "__main__":
    main()
