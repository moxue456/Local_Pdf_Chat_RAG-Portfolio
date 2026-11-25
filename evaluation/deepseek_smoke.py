"""One-shot DeepSeek smoke on three fixed synthetic questions."""

import argparse
import json
import os
import re
from dataclasses import asdict
from io import BytesIO
from pathlib import Path
from time import perf_counter

import requests
from dotenv import dotenv_values
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

from evaluation.__main__ import DEFAULT_DATASET, read_jsonl
from evaluation.corpus import documents, evidence_manifest
from evaluation.metrics import evaluate
from evaluation.smoke import QUERY_IDS


OFFICIAL_URLS = {"https://api.deepseek.com" + suffix for suffix in
                 ("", "/v1", "/chat/completions", "/v1/chat/completions")}
ROOT = Path(__file__).resolve().parents[1]
HTTP_ERRORS = {
    400: "invalid_request", 401: "authentication_rejected", 402: "insufficient_balance",
    403: "access_denied", 404: "endpoint_or_model_not_found", 422: "invalid_parameters",
    429: "rate_limited", 500: "provider_error", 503: "provider_overloaded",
}


def settings():
    path = ROOT / ".env"
    local = dotenv_values(path, interpolate=False) if path.exists() else {}
    key = os.environ.get("DEEPSEEK_API_KEY", local.get("DEEPSEEK_API_KEY") or "").strip()
    url = os.environ.get("DEEPSEEK_API_URL", local.get("DEEPSEEK_API_URL", "https://api.deepseek.com"))
    model = os.environ.get("DEEPSEEK_MODEL_NAME", local.get("DEEPSEEK_MODEL_NAME", "deepseek-flash"))
    if (not key or key.lower().startswith(("your", "example", "placeholder", "$"))
            or any(char.isspace() for char in key)
            or not re.fullmatch(r"[!-~]+", key)):
        return None, "DEEPSEEK_API_KEY missing or placeholder"
    if not isinstance(url, str) or url.strip().rstrip("/") not in OFFICIAL_URLS:
        return None, "DEEPSEEK_API_URL does not identify the official HTTPS endpoint"
    if model not in ("deepseek-flash", "deepseek-v4-pro"):
        return None, "DEEPSEEK_MODEL_NAME is missing or not confirmed for this run"
    return (key, url.strip().rstrip("/"), model), None


def single_request(session, report, row, checkpoint):
    """Enforce the budget at the HTTP boundary and journal the attempt before POST."""
    def send(url, *, data, headers, timeout):
        if (row["api_requested"] or report["generated_requests"] >= len(QUERY_IDS)
                or url not in OFFICIAL_URLS or row["query_id"] not in QUERY_IDS):
            raise RuntimeError("DeepSeek request budget or URL violation")
        row["api_requested"] = True
        report["generated_requests"] += 1
        checkpoint()
        return session.post(url, data=data, headers=headers, timeout=(10, 60),
                            allow_redirects=False)
    return send


def safe_text(text, key):
    text = text.replace(key, "[REDACTED]")
    text = re.sub(r"(?i)\b(?:Bearer\s+\S+|sk-[a-z0-9_-]{12,})", "[REDACTED]", text)
    return re.sub(r"(?im)^.*\b(?:authorization|api[_ -]?key|password|token)\s*[:=].*$",
                  "[REDACTED]", text)


def ratio(numerator, denominator):
    return {"value": numerator / denominator if denominator else None,
            "numerator": numerator, "denominator": denominator}


def summarize(dataset, report):
    predictions = report["predictions"]
    manifest = {item.evidence_id: item for item in evidence_manifest().values()}
    score = evaluate(dataset, [
        {**row, "latency_ms": row["latency_ms"] or 0.0} for row in predictions
    ], manifest)
    parsed = [row for row in predictions if row["json_parsed"] is not None]
    schema = [row for row in parsed if row["json_parsed"]]
    attempts = [item for row in predictions for item in row["citation_checks"]]
    return {
        "json_parsing_success": ratio(sum(row["json_parsed"] for row in parsed), len(parsed)),
        "json_schema_compliance": ratio(sum(row["schema_valid"] is True for row in parsed), len(parsed)),
        "schema_compliance_among_parsed": ratio(sum(row["schema_valid"] is True for row in schema), len(schema)),
        "citation_id_validity": ratio(sum(item["id_valid"] for item in attempts), len(attempts)),
        "citation_location_accuracy": ratio(
            sum(row["correct_locations"] for row in score["per_query"]), score["location_attempts"]
        ),
        "answerable_citation_completeness": ratio(0, 0),  # Reviewed against claims after the run.
        "no_answer_refused": next((row["status"] == "refused" for row in predictions
                                   if row["query_id"] == "q11" and row["json_parsed"] is not None), None),
        "end_to_end_ms": {row["query_id"]: row["latency_ms"] for row in predictions
                          if row["api_requested"]},
    }


def run(models, configuration, report, checkpoint):
    import torch
    from requests.exceptions import ConnectTimeout, ReadTimeout, SSLError
    from sentence_transformers import CrossEncoder, SentenceTransformer

    from core import embeddings, reranker
    from core.evidence import AnswerResult, _decode_model_json, validate_answer
    from core.generator import _prepare_answer
    from core.knowledge_base import ingest_documents
    from core.llm_client import call_deepseek_api

    key, _, _ = configuration
    torch.set_num_threads(4)
    embedding = SentenceTransformer(str(models.embedding), device="cpu", local_files_only=True)
    cross = CrossEncoder(str(models.cross_encoder), device="cpu", local_files_only=True)
    embeddings.get_embed_model = lambda: embedding
    reranker.get_cross_encoder = lambda: cross
    ingest_documents([(BytesIO(data), name) for name, data in documents().items()])

    with requests.Session() as session:
        session.trust_env = False
        session.mount("https://", HTTPAdapter(max_retries=Retry(total=0)))
        for row in report["predictions"]:
            start = perf_counter()
            try:
                prepared = _prepare_answer(row["question"], False, "deepseek", None, max_iterations=1)
            except Exception as error:
                row.update(retrieval_status="failed", error_code="retrieval_error",
                           detail=type(error).__name__)
            else:
                if isinstance(prepared, AnswerResult):
                    row.update(retrieval_status="empty", error_code="retrieval_empty")
                else:
                    prompt, candidates = prepared
                    row.update(retrieval_status="ok", candidate_evidence=[
                        {key: value for key, value in asdict(item).items() if key != "text"}
                        for item in candidates
                    ])
            end_retrieval = perf_counter()
            row["retrieval_ms"] = (end_retrieval - start) * 1000
            if row["retrieval_status"] != "ok":
                row["latency_ms"] = row["retrieval_ms"]
                checkpoint()
                continue
            stop = False
            try:
                response = call_deepseek_api(
                    prompt, temperature=0.0, max_tokens=512, extra_payload={"thinking": {"type": "disabled"}},
                    transport=single_request(session, report, row, checkpoint),
                )
                row["http_status"] = response.status_code
                if response.status_code != 200:
                    row.update(status="error", error_code="generation_error",
                               detail=HTTP_ERRORS.get(response.status_code, "unexpected_http_status"))
                    stop = True
                else:
                    envelope = response.json()
                    choice = envelope["choices"][0]
                    raw = choice["message"]["content"]
                    if not isinstance(raw, str):
                        raise TypeError("Invalid completion envelope")
                    row["finish_reason"] = choice.get("finish_reason") if choice.get("finish_reason") in (
                        "stop", "length", "content_filter", "tool_calls", "insufficient_system_resource"
                    ) else None
                    result = validate_answer(raw, candidates)
                    row["json_parsed"] = result.error_code != "invalid_json"
                    if row["json_parsed"]:
                        payload = _decode_model_json(raw)
                        row["schema_valid"] = (
                            isinstance(payload, dict)
                            and isinstance(payload.get("answer"), str)
                            and result.error_code != "invalid_schema"
                            and all(isinstance(item, dict) and isinstance(item.get("evidence_id"), str)
                                    and isinstance(item.get("quote"), str) for item in payload["citations"])
                        )
                    row.update(status=result.status, error_code=result.error_code,
                               answer=safe_text(result.answer, key),
                               citation_checks=[asdict(check) for check in result.citation_checks],
                               sources=[{**item.evidence.prompt_record(),
                                         "quote": safe_text(item.quote, key)} for item in result.citations])
                    if row["schema_valid"] is False:
                        row["error_code"] = "invalid_schema"
                    report["successful_generations"] += 1
            except (requests.RequestException, TypeError, KeyError, ValueError, IndexError,
                    AttributeError, RuntimeError) as error:
                detail = ("connect_timeout" if isinstance(error, ConnectTimeout) else
                          "read_timeout" if isinstance(error, ReadTimeout) else
                          "tls_error" if isinstance(error, SSLError) else
                          "connection_error" if isinstance(error, requests.ConnectionError) else
                          "invalid_service_envelope" if row["http_status"] == 200 else "request_error")
                row.update(status="error", error_code="generation_error", detail=detail)
                stop = True
            finished = perf_counter()
            row["generation_ms"] = (finished - end_retrieval) * 1000 if row["api_requested"] else None
            row["latency_ms"] = (finished - start) * 1000
            checkpoint()
            if stop:
                break


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--embedding", required=True, type=Path)
    parser.add_argument("--cross-encoder", required=True, type=Path)
    args = parser.parse_args(argv)
    dataset = [row for row in read_jsonl(DEFAULT_DATASET) if row["query_id"] in QUERY_IDS]
    report = {
        "status": "blocked", "model": None, "generated_requests": 0, "successful_generations": 0,
        "predictions": [{
            "query_id": row["query_id"], "question": row["question"], "status": "not_run",
            "retrieval_status": "not_run", "model": None, "retrieval_ms": None,
            "api_requested": False, "http_status": None, "generation_ms": None, "latency_ms": None,
            "json_parsed": None, "schema_valid": None, "error_code": None, "detail": None,
            "candidate_evidence": [], "sources": [], "citation_checks": [],
        } for row in dataset],
    }
    destination = ROOT / "evaluation/results/p2-deepseek-smoke.json"
    with destination.open("x", encoding="utf-8") as stream:
        def checkpoint():
            stream.seek(0)
            json.dump(report, stream, indent=2, ensure_ascii=False)
            stream.truncate()
            stream.flush()

        checkpoint()
        try:
            configuration, error = settings()
            if error:
                report["detail"] = error
            else:
                key, url, model = configuration
                report.update(model=model, endpoint=url, status="running")
                for row in report["predictions"]:
                    row["model"] = model
                os.environ.update(PYTHON_DOTENV_DISABLED="1", RAG_SKIP_BACKEND_PROBE="1",
                                  HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                                  DEEPSEEK_API_KEY=key, DEEPSEEK_API_URL=url, DEEPSEEK_MODEL_NAME=model)
                run(args, configuration, report, checkpoint)
                report["status"] = ("measured" if report["successful_generations"] == len(dataset)
                                    else "partial" if report["generated_requests"] else "blocked")
        except Exception as error:
            report.update(status="partial" if report["generated_requests"] else "blocked",
                          detail=type(error).__name__)
        finally:
            report["summary"] = summarize(dataset, report)
            checkpoint()
    print(f'{report["status"]}: {report["generated_requests"]} generation request(s)')


if __name__ == "__main__":
    main()
