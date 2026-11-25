"""Evaluate retrieval, citation integrity and refusal independently."""

import math
from collections.abc import Mapping


def ranking_scores(ranked_ids, relevant_ids, k):
    """Binary relevance. Repeated evidence receives credit once."""
    if k < 1:
        raise ValueError("k must be positive")
    relevant = set(relevant_ids)
    if not relevant:
        raise ValueError("At least one relevant evidence ID is required")
    seen, hits = set(), []
    for index, identifier in enumerate(ranked_ids, 1):
        if identifier in relevant and identifier not in seen:
            hits.append(index)
            seen.add(identifier)
    gain = sum(1 / math.log2(index + 1) for index in hits if index <= k)
    ideal = sum(1 / math.log2(index + 1) for index in range(1, min(k, len(relevant)) + 1))
    return sum(index <= k for index in hits) / len(relevant), 1 / hits[0] if hits else 0.0, gain / ideal


def percentile(values, quantile):
    """Linear interpolation between adjacent sorted observations."""
    if not values:
        return None
    ordered = sorted(values)
    rank = (len(ordered) - 1) * quantile
    lower = math.floor(rank)
    return ordered[lower] + (ordered[math.ceil(rank)] - ordered[lower]) * (rank - lower)


def _unique_by_query(items):
    result = {}
    for item in items:
        query_id = item["query_id"]
        if query_id in result:
            raise ValueError(f"Duplicate query_id: {query_id}")
        result[query_id] = item
    return result


def _ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def evaluate(dataset, predictions, evidence_manifest: Mapping, k=5):
    gold, predicted = _unique_by_query(dataset), _unique_by_query(predictions)
    if gold.keys() != predicted.keys():
        raise ValueError("Predictions must cover exactly the dataset query IDs")
    if k < 1:
        raise ValueError("k must be positive")

    recall = reciprocal_rank = reciprocal_rank_at_k = ndcg = 0.0
    retrieval_count = attempted = valid = located = returned = location_attempts = refused = no_answer = 0
    latency = []
    per_query = []
    for query_id, item in gold.items():
        row = predicted[query_id]
        ranked = row["candidate_evidence"] if row.get("retrieval_status", "ok") == "ok" else []
        candidates = {candidate["evidence_id"] for candidate in ranked}
        checks = row["citation_checks"]
        sources = row["sources"]
        elapsed = row["latency_ms"]
        if isinstance(elapsed, bool) or not math.isfinite(elapsed) or elapsed < 0:
            raise ValueError(f"Invalid latency for {query_id}")
        latency.append(elapsed)
        valid_count = sum(check.get("evidence_id") in candidates for check in checks)
        fields = ("document_id", "chunk_id", "filename", "page", "location", "url", "title", "type")
        eligible = {}
        for check in checks:
            key = check.get("evidence_id")
            if key in candidates and check.get("quote_matches", True) is True:
                eligible[key] = eligible.get(key, 0) + 1
        location_count = 0
        for source in sources:
            key = source["evidence_id"]
            reference = evidence_manifest.get(key)
            if row["status"] != "answered" or not eligible.get(key) or reference is None:
                continue
            if all(source.get(field) == getattr(reference, field) for field in fields):
                location_count += 1
                eligible[key] -= 1
        location_opportunities = max(len(checks), len(sources))
        if item["answerable"] and row["status"] != "not_run":
            location_opportunities = max(1, location_opportunities)
        location_attempts += location_opportunities
        attempted += len(checks)
        valid += valid_count
        located += location_count
        returned += len(sources)
        details = {"query_id": query_id, "query_type": item["query_type"],
                   "status": row["status"], "latency_ms": elapsed,
                   "attempted_citations": len(checks), "valid_citation_ids": valid_count,
                   "returned_citations": len(sources), "location_attempts": location_opportunities,
                   "correct_locations": location_count}
        if item["answerable"]:
            scores = ranking_scores(
                [candidate["evidence_id"] for candidate in ranked],
                item["relevant_evidence_ids"], k,
            )
            retrieval_count += 1
            recall += scores[0]
            reciprocal_rank += scores[1]
            truncated_rank = scores[1] if scores[1] >= 1 / k else 0.0
            reciprocal_rank_at_k += truncated_rank
            ndcg += scores[2]
            details.update(recall_at_k=scores[0], reciprocal_rank=scores[1], mrr_at_k=truncated_rank, ndcg_at_k=scores[2])
        else:
            if row["status"] != "not_run":
                no_answer += 1
                refused += row["status"] == "refused"
        per_query.append(details)

    return {
        "k": k, "queries": len(gold), "retrieval_queries": retrieval_count,
        "recall_at_k": _ratio(recall, retrieval_count), "mrr": _ratio(reciprocal_rank, retrieval_count),
        "mrr_at_k": _ratio(reciprocal_rank_at_k, retrieval_count), "ndcg_at_k": _ratio(ndcg, retrieval_count),
        "citation_id_validity": _ratio(valid, attempted), "attempted_citations": attempted,
        "citation_location_accuracy": _ratio(located, location_attempts),
        "location_attempts": location_attempts, "returned_citations": returned,
        "unanswerable_refusal_rate": _ratio(refused, no_answer), "unanswerable_queries": no_answer,
        "latency_p50_ms": percentile(latency, 0.50), "latency_p95_ms": percentile(latency, 0.95),
        "per_query": per_query,
    }
