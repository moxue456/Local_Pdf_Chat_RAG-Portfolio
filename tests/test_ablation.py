from dataclasses import asdict

import pytest

from evaluation.__main__ import DEFAULT_DATASET, read_jsonl
from evaluation.ablation import DEV_DATASET, check_splits, reciprocal_rank_fusion, rerank_ids
from evaluation.corpus import evidence_manifest
from evaluation.metrics import evaluate, ranking_scores


def test_repeated_ids_do_not_move_later_evidence_up():
    assert ranking_scores(["x", "x", "a"], ["a"], 2) == (0, 1 / 3, 0)


def test_development_data_is_disjoint_and_evidence_matches():
    manifest = {item.evidence_id: item for item in evidence_manifest().values()}
    development, test = read_jsonl(DEV_DATASET), read_jsonl(DEFAULT_DATASET)
    check_splits(development, test, manifest)
    with pytest.raises(ValueError, match="overlapping"):
        check_splits(development, development, manifest)


def test_rrf_and_rerank_use_only_input_candidates():
    assert reciprocal_rank_fusion([["a", "b"], ["c", "b"]]) == ["b", "a", "c"]

    class Encoder:
        def predict(self, pairs):
            assert pairs == [("q", "first"), ("q", "second")]
            return [0.25, 0.75]

    assert rerank_ids(Encoder(), "q", ["a", "b"], {"a": "first", "b": "second"}) == ["b", "a"]

    class FailedEncoder:
        def predict(self, pairs):
            return [float("nan")]

    with pytest.raises(ValueError, match="invalid scores"):
        rerank_ids(FailedEncoder(), "q", ["a"], {"a": "first"})


def test_mrr_at_five_and_failed_citations_use_conservative_denominators():
    manifest = {item.evidence_id: item for item in evidence_manifest().values()}
    gold = read_jsonl(DEFAULT_DATASET)[0]
    key = gold["relevant_evidence_ids"][0]
    record = asdict(manifest[key])
    prediction = {
        "query_id": gold["query_id"], "status": "answered", "latency_ms": 12,
        "candidate_evidence": [{"evidence_id": str(i)} for i in range(5)] + [record],
        "citation_checks": [{"evidence_id": key}, {"evidence_id": "fake"}],
        "sources": [record, record],
    }
    result = evaluate([gold], [prediction], manifest, 5)
    assert result["mrr"] == 1 / 6
    assert result["mrr_at_k"] == 0
    assert result["citation_id_validity"] == result["citation_location_accuracy"] == 0.5
    prediction.update(status="error", sources=[], citation_checks=[])
    failure = evaluate([gold], [prediction], manifest, 5)
    assert failure["citation_location_accuracy"] == 0
    assert failure["location_attempts"] == 1
    prediction["retrieval_status"] = "failed"
    assert evaluate([gold], [prediction], manifest, 5)["mrr"] == 0


def test_retrieval_only_is_not_treated_as_refusal():
    no_answer = next(row for row in read_jsonl(DEFAULT_DATASET) if not row["answerable"])
    row = {"query_id": no_answer["query_id"], "status": "not_run", "latency_ms": 1,
           "candidate_evidence": [], "sources": [], "citation_checks": []}
    report = evaluate([no_answer], [row], {})
    assert report["unanswerable_refusal_rate"] is None
    assert report["citation_location_accuracy"] is None


def test_model_transport_and_protocol_errors_are_distinguishable():
    from core.evidence import validate_answer

    assert validate_answer("not JSON", []).error_code == "invalid_json"
    assert validate_answer("{}", []).error_code == "invalid_schema"



def test_smoke_records_blocked_probe_without_model_calls(tmp_path, monkeypatch):
    import json
    from evaluation import smoke

    monkeypatch.setattr(smoke, "probe", lambda: ([], "ConnectionError"))
    monkeypatch.setattr(smoke, "local_predictions",
                        lambda _: pytest.fail("Unreachable model must never be called"))
    path = tmp_path / "smoke.json"
    smoke.main(["--output", str(path)])
    result = json.loads(path.read_text(encoding="utf-8"))
    assert result["status"] == "blocked"
    assert result["generated_requests"] == 0
    assert result["json_protocol_failure_rate"] is None
