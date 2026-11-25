import math
from dataclasses import asdict

import pytest

from evaluation.__main__ import DEFAULT_DATASET, main, read_jsonl, review_rows, write_jsonl
from evaluation.corpus import evidence_manifest
from evaluation.metrics import evaluate, percentile, ranking_scores


def test_ranking_scores_known_values_and_no_duplicate_credit():
    recall, mrr, ndcg = ranking_scores(["noise", "a", "a", "b"], ["a", "b"], 2)
    assert recall == 0.5
    assert mrr == 0.5
    assert ndcg == pytest.approx((1 / math.log2(3)) / (1 + 1 / math.log2(3)))
    assert ranking_scores(["noise", "a"], ["a"], 1) == (0, 0.5, 0)
    assert percentile([10, 20, 50], 0.95) == pytest.approx(47)


def test_dataset_labels_resolve_to_canonical_corpus():
    rows = read_jsonl(DEFAULT_DATASET)
    manifest = {item.evidence_id: item for item in evidence_manifest().values()}
    assert len(rows) == len({row["query_id"] for row in rows}) == 18
    assert {row["query_type"] for row in rows} == {
        "keyword", "paraphrase", "multi_document", "cross_page", "unanswerable",
        "conflict", "source_disambiguation",
    }
    for row in rows:
        evidence = [manifest[key] for key in row["relevant_evidence_ids"]]
        assert bool(evidence) == bool(row["key_facts"]) == row["answerable"]
        assert [item.chunk_id for item in evidence] == row["relevant_chunk_ids"]
        assert {item.document_id for item in evidence} == set(row["relevant_document_ids"])


def test_score_reports_invalid_ids_bad_locations_and_only_explicit_refusals():
    dataset = read_jsonl(DEFAULT_DATASET)
    examples = [dataset[0], next(row for row in dataset if not row["answerable"])]
    manifest = {item.evidence_id: item for item in evidence_manifest().values()}
    key = examples[0]["relevant_evidence_ids"][0]
    record = asdict(manifest[key])
    predictions = [{
        "query_id": examples[0]["query_id"], "status": "answered", "answer": "210 bar",
        "candidate_evidence": [record], "latency_ms": 10.0,
        "sources": [record, dict(record, page=99)],
        "citation_checks": [{"evidence_id": key}, {"evidence_id": "invented"}],
    }, {
        "query_id": examples[1]["query_id"], "status": "error", "answer": "",
        "candidate_evidence": [], "latency_ms": 30.0,
        "sources": [], "citation_checks": [],
    }]
    report = evaluate(examples, predictions, manifest, k=1)
    assert (report["recall_at_k"], report["mrr"], report["ndcg_at_k"]) == (1, 1, 1)
    assert report["citation_id_validity"] == report["citation_location_accuracy"] == 0.5
    assert report["unanswerable_refusal_rate"] == 0
    assert (report["latency_p50_ms"], report["latency_p95_ms"]) == (20, 29)
    assert list(review_rows(examples, predictions))[0]["answer_faithfulness"] is None
    with pytest.raises(ValueError, match="exactly"):
        evaluate(examples, predictions[:1], manifest)


def test_scoring_and_review_cli_accept_complete_offline_replay(tmp_path, capsys):
    rows = read_jsonl(DEFAULT_DATASET)
    manifest = {item.evidence_id: item for item in evidence_manifest().values()}
    predictions = [{
        "query_id": row["query_id"], "status": "answered" if row["answerable"] else "refused",
        "answer": "test replay", "latency_ms": 1.0,
        "candidate_evidence": [asdict(manifest[key]) for key in row["relevant_evidence_ids"]],
        "sources": [], "citation_checks": [],
    } for row in rows]
    path = tmp_path / "predictions.jsonl"
    review = tmp_path / "review.jsonl"
    write_jsonl(path, predictions)
    main(["score", str(path)])
    assert '"queries": 18' in capsys.readouterr().out
    main(["review", str(path), str(review)])
    assert len(read_jsonl(review)) == 18
