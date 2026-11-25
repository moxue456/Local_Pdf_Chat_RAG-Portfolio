"""Fixed-corpus, single-round retrieval ablation using local model snapshots."""

import argparse
import hashlib
import json
import math
import os
import platform
from dataclasses import asdict
from importlib.metadata import version
from io import BytesIO
from pathlib import Path
from statistics import median
from time import perf_counter

from core.evidence import Evidence
from evaluation.__main__ import DEFAULT_DATASET, read_jsonl, write_jsonl
from evaluation.corpus import documents, evidence_manifest
from evaluation.metrics import evaluate


METHODS = ("bm25", "dense", "hybrid", "rrf")
DEV_DATASET = DEFAULT_DATASET.with_name("development.jsonl")
RRF_CONSTANT = 60
K = 5
CPU_THREADS = 4


def reciprocal_rank_fusion(rankings, constant=RRF_CONSTANT):
    scores = {}
    for ranking in rankings:
        seen = set()
        for rank, key in enumerate(ranking, 1):
            if key not in seen:
                scores[key] = scores.get(key, 0) + 1 / (constant + rank)
                seen.add(key)
    # Python sort preserves insertion order for exact ties, dense branch first.
    return sorted(scores, key=scores.get, reverse=True)


def check_splits(development, held_out, manifest):
    for split in (development, held_out):
        for row in split:
            selected = [manifest[key] for key in row["relevant_evidence_ids"]]
            if (bool(selected) != row["answerable"]
                    or [item.chunk_id for item in selected] != row["relevant_chunk_ids"]
                    or {item.document_id for item in selected} != set(row["relevant_document_ids"])):
                raise ValueError(f"Inconsistent gold data for {row['query_id']}")
    for field in ("query_id", "question"):
        dev, test = [{row[field].strip().casefold() for row in split}
                     for split in (development, held_out)]
        if dev & test or len(dev) != len(development) or len(test) != len(held_out):
            raise ValueError(f"Duplicate or overlapping split field: {field}")


def rerank_ids(encoder, question, ids, contents):
    if not ids:
        return []
    scores = list(encoder.predict([(question, contents[key]) for key in ids]))
    if len(scores) != len(ids) or any(not math.isfinite(float(score)) for score in scores):
        raise ValueError("CrossEncoder returned invalid scores")
    return [key for key, _ in sorted(zip(ids, scores), key=lambda pair: pair[1], reverse=True)]


def retrieve(method, question, dense, sparse, budget):
    from core.embeddings import encode_query
    from core.retriever import hybrid_merge

    if method != "bm25":
        docs, ids, metadata = dense.search(encode_query(question), k=budget, strict=True)
        if not ids:
            raise RuntimeError("Ready dense index returned no candidates")
    if method != "dense":
        sparse_hits = sparse.search(question, top_k=budget)
    if method == "dense":
        return ids
    if method == "bm25":
        return [item["id"] for item in sparse_hits]
    if method == "rrf":
        return reciprocal_rank_fusion([ids, [item["id"] for item in sparse_hits]])[:budget]
    semantic = {"documents": [docs], "ids": [ids], "metadatas": [metadata]}
    return [key for key, _ in hybrid_merge(semantic, sparse_hits,
                                          metadata_by_id=dense.metadatas_map)][:budget]


def run_split(rows, strategies, dense, sparse, budget, repetitions):
    results = {method: [] for method in strategies}
    for row in rows:
        measurements = {method: [] for method in strategies}
        for repeat in range(repetitions):
            methods = list(strategies)
            offset = repeat % len(methods)
            for label in methods[offset:] + methods[:offset]:
                method, encoder = strategies[label]
                start = perf_counter()
                try:
                    ids = retrieve(method, row["question"], dense, sparse, budget)
                    if encoder is not None:
                        ids = rerank_ids(encoder, row["question"], ids, dense.contents_map)
                    status, failure = "ok", None
                except Exception as error:
                    ids, status, failure = [], "failed", type(error).__name__
                measurements[label].append((ids, (perf_counter() - start) * 1000, status, failure))
        for label, attempts in measurements.items():
            ids, _, status, failure = attempts[0]
            if any(other != ids or outcome != status for other, _, outcome, _ in attempts[1:]):
                ids, status, failure = [], "failed", "InconsistentRepetitions"
            samples = [elapsed for _, elapsed, _, _ in attempts]
            candidates = [Evidence.from_hit(dense.contents_map[key], key, dense.metadatas_map[key])
                          for key in ids]
            predicted = {item.evidence_id for item in candidates[:K]}
            missing = sorted(set(row["relevant_evidence_ids"]) - predicted)
            results[label].append({
                "query_id": row["query_id"], "question": row["question"],
                "query_type": row["query_type"], "status": "not_run",
                "retrieval_status": status, "failure": failure, "missing_top_5": missing,
                "candidate_evidence": [asdict(item) for item in candidates],
                "sources": [], "citation_checks": [], "latency_ms": median(samples),
                "latency_samples_ms": samples,
            })
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--embedding", required=True, type=Path)
    parser.add_argument("--cross-encoder", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--repetitions", type=int, default=3)
    args = parser.parse_args(argv)
    if args.repetitions < 1:
        parser.error("--repetitions must be positive")
    os.environ.update(PYTHON_DOTENV_DISABLED="1", HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    for key in ("SERPAPI_KEY", "SILICONFLOW_API_KEY", "MAGICK_API_KEY", "DEEPSEEK_API_KEY"):
        os.environ.pop(key, None)

    import torch
    from sentence_transformers import CrossEncoder, SentenceTransformer
    from config import CHUNK_OVERLAP, CHUNK_SIZE, HYBRID_ALPHA, RETRIEVAL_TOP_K
    from core import embeddings
    from core.knowledge_base import index_snapshot, ingest_documents

    test = read_jsonl(DEFAULT_DATASET)
    dev = read_jsonl(DEV_DATASET)
    manifest = {item.evidence_id: item for item in evidence_manifest().values()}
    check_splits(dev, test, manifest)
    torch.set_num_threads(CPU_THREADS)
    model = SentenceTransformer(str(args.embedding), device="cpu", local_files_only=True)
    # Preload the exact snapshot while keeping the production encode functions.
    embeddings.get_embed_model = lambda: model
    ingest_documents([(BytesIO(data), name) for name, data in documents().items()])
    dense, sparse = index_snapshot()

    warmup = "Unscored hydraulic pump warmup"
    strategies = {method: (method, None) for method in METHODS}
    for method in strategies:
        retrieve(method, warmup, dense, sparse, RETRIEVAL_TOP_K)
    args.output.mkdir(parents=True, exist_ok=False)
    results = run_split(dev, strategies, dense, sparse, RETRIEVAL_TOP_K, args.repetitions)
    dev_summary = {name: evaluate(dev, predictions, manifest, K)
                   for name, predictions in results.items()}
    for name, predictions in results.items():
        write_jsonl(args.output / f"dev_{name}.jsonl", predictions)

    eligible = [name for name in METHODS
                if all(row["retrieval_status"] == "ok" for row in results[name])]
    if not eligible:
        raise RuntimeError("No successful baseline on the development set")
    winner = max(eligible, key=lambda name: tuple(
        dev_summary[name][measure] for measure in ("ndcg_at_k", "mrr_at_k", "recall_at_k")
    ))
    cross_status = "ok"
    try:
        cross = CrossEncoder(str(args.cross_encoder), device="cpu", local_files_only=True)
        rerank_ids(cross, warmup, dense.id_order[:RETRIEVAL_TOP_K],
                   dense.contents_map)
    except Exception as error:
        cross_status = type(error).__name__
    else:
        strategies[f"{winner}_cross_encoder"] = (winner, cross)

    results = run_split(test, strategies, dense, sparse, RETRIEVAL_TOP_K, args.repetitions)
    test_summary = {name: evaluate(test, predictions, manifest, K)
                    for name, predictions in results.items()}
    for name, predictions in results.items():
        write_jsonl(args.output / f"test_{name}.jsonl", predictions)
        test_summary[name]["misses"] = [
            row["query_id"] for row in predictions if row["missing_top_5"] or row["failure"]
        ]
        test_summary[name]["retrieval_errors"] = {
            row["query_id"]: row["failure"] for row in predictions if row["failure"]
        }
    summary = {
        "configuration": {
            "embedding_revision": args.embedding.name, "cross_encoder_revision": args.cross_encoder.name,
            "device": "cpu", "cpu_threads": CPU_THREADS, "platform": platform.platform(),
            "python": platform.python_version(), "torch": str(torch.__version__),
            "sentence_transformers": version("sentence-transformers"),
            "chunk_size": CHUNK_SIZE, "chunk_overlap": CHUNK_OVERLAP, "hybrid_alpha": HYBRID_ALPHA,
            "rrf_constant": RRF_CONSTANT, "candidate_budget": RETRIEVAL_TOP_K, "k": K,
            "documents": {name: hashlib.sha256(data).hexdigest() for name, data in documents().items()},
            "development_set_sha256": hashlib.sha256(DEV_DATASET.read_bytes()).hexdigest(),
            "test_set_sha256": hashlib.sha256(DEFAULT_DATASET.read_bytes()).hexdigest(),
            "chunks": dense.total_chunks, "repetitions": args.repetitions,
        },
        "dev_selected_baseline": winner, "cross_encoder_warmup": cross_status,
        "development": dev_summary, "held_out": test_summary,
    }
    (args.output / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2),
                                             encoding="utf-8")
    print(json.dumps({name: {key: value for key, value in score.items() if key != "per_query"}
                      for name, score in test_summary.items()}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
