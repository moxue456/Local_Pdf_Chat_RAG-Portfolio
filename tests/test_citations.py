import asyncio
import json
from io import BytesIO

import httpx
import numpy as np
import pytest

from api_router import app
from core import generator, knowledge_base as kb, retriever
from core.bm25_index import BM25IndexManager
from core.evidence import Evidence, validate_answer
from core.vector_store import VectorStore
from evaluation.corpus import documents, evidence_manifest, pdf_bytes


@pytest.fixture
def local_stubs(monkeypatch):
    monkeypatch.setattr(kb, "vector_store", VectorStore())
    monkeypatch.setattr(kb, "bm25_manager", BM25IndexManager())
    monkeypatch.setattr(kb, "encode_texts",
                        lambda texts, **kwargs: np.zeros((len(texts), 2), dtype="float32"))
    monkeypatch.setattr(retriever, "encode_query", lambda _: np.zeros((1, 2), dtype="float32"))
    monkeypatch.setattr(retriever, "MAX_RETRIEVAL_ITERATIONS", 1)
    monkeypatch.setattr(retriever, "rerank_results", lambda q, docs, ids, meta, top_k: [
        (chunk_id, {"content": text, "metadata": metadata})
        for chunk_id, text, metadata in zip(ids, docs, meta)
    ][:top_k])

    def set_response(build):
        def llm(prompt, *args, **kwargs):
            prefix = "证据 JSON：\n"
            candidates = json.loads(prompt.split(prefix, 1)[1].split("\n\n问题：", 1)[0])
            return json.dumps(build(candidates), ensure_ascii=False)

        monkeypatch.setattr(generator, "call_cloud_api", llm)
    return set_response


def answered(citations, answer="The supported answer."):
    return {"status": "answered", "answer": answer, "citations": citations}


def cite(evidence):
    return {"evidence_id": evidence["evidence_id"], "quote": evidence["text"]}


def test_pdf_upload_to_verified_answer(local_stubs):
    local_stubs(lambda rows: answered([cite(next(row for row in rows if row["page"] == 2))],
                                     "The setpoint is 230 bar."))

    async def exercise():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                     base_url="http://testserver") as client:
            pdf = pdf_bytes(["Rated pressure 210 bar.", "Relief valve setpoint 230 bar."])
            upload = await client.post("/api/upload", files={"file": ("original.pdf", pdf)})
            assert upload.status_code == 200
            assert upload.json()["file_info"]["chunks"] == 2
            answer = await client.post("/api/ask", json={
                "question": "What is the setpoint?", "include_candidates": True,
            })
            assert answer.status_code == 200
            return answer.json()

    result = asyncio.run(exercise())
    assert result["status"] == "answered"
    assert len(result["candidate_evidence"]) == 2
    source, = result["sources"]
    assert source["filename"] == "original.pdf"
    assert source["page"] == 2
    assert source["quote"] == "Relief valve setpoint 230 bar."
    assert source["document_id"] and source["chunk_id"]
    assert result["citation_checks"] == [{
        "evidence_id": source["evidence_id"], "id_valid": True,
        "quote_matches": True, "supports_claim": "not_assessed",
    }]
    assert "[本地文档: original.pdf, 第 2 页]" in result["answer"]
    assert isinstance(generator.query_answer("What is the setpoint?"), str)


@pytest.mark.parametrize(("mode", "id_valid", "quote_matches"), [
    ("unknown_id", False, None),
    ("hallucinated_source", True, True),
    ("wrong_quote", True, False),
])
def test_rejects_invalid_model_references(local_stubs, mode, id_valid, quote_matches):
    kb.ingest_documents([(BytesIO(b"Pump AX-17."), "manual.txt")])

    def response(rows):
        reference = cite(rows[0])
        if mode == "unknown_id":
            reference["evidence_id"] = "ev_" + "0" * 24
        if mode == "wrong_quote":
            reference["quote"] = "Pump AX-99."
        text = "答案\n来源：invented.pdf 第 42 页" if mode == "hallucinated_source" else "答案"
        return answered([reference], text)

    local_stubs(response)
    result = generator.query_answer_result("Which model?")
    assert result.status == "unverified"
    assert not result.citations
    assert "invented.pdf" not in result.answer
    check, = result.citation_checks
    assert (check.id_valid, check.quote_matches) == (id_valid, quote_matches)


def test_mixed_web_and_local_multi_document_references(local_stubs, monkeypatch):
    kb.ingest_documents([(BytesIO(b"Filter F-44."), "parts.txt"),
                         (BytesIO(b"Oil ISO VG 46."), "oil.md")])
    monkeypatch.setattr(retriever, "check_serpapi_key", lambda: True)
    monkeypatch.setattr(retriever, "search_web", lambda _: [
        {"title": "Bulletin", "url": "https://example.test/spec", "snippet": "Revised instructions."},
    ])
    local_stubs(lambda rows: answered([cite(row) for row in rows]))
    result = generator.query_answer_result("Which supplies?", enable_web_search=True)
    assert result.status == "answered"
    by_name = {entry.evidence.filename: entry.evidence for entry in result.citations}
    assert set(by_name) == {None, "parts.txt", "oil.md"}
    assert by_name["parts.txt"].location == "全文"
    assert by_name["oil.md"].page is None
    web = by_name[None]
    assert (web.type, web.title, web.url, web.page, web.location) == (
        "网络来源", "Bulletin", "https://example.test/spec", None, None,
    )


def test_no_answer_is_explicit_and_has_no_citations(local_stubs):
    kb.ingest_documents([(BytesIO(b"Pump AX-17."), "manual.txt")])
    local_stubs(lambda rows: {"status": "refused", "answer": "", "citations": []})
    result = generator.query_answer_result("What is the shaft diameter?")
    assert result.status == "refused"
    assert result.candidate_evidence and not result.citations
    assert "证据不足" in result.answer


def test_corpus_ids_match_ingestion_and_stay_stable_across_identical_uploads(local_stubs):
    expected = {item.evidence_id: item for item in evidence_manifest().values()}
    for files in (list(documents().items()), list(reversed(list(documents().items())))):
        kb.ingest_documents([(BytesIO(data), name) for name, data in files])
        dense, _ = kb.index_snapshot()
        actual = [Evidence.from_hit(dense.contents_map[key], key, dense.metadatas_map[key])
                  for key in dense.id_order]
        assert {item.evidence_id: item for item in actual} == expected


def test_provider_reasoning_is_removed_without_editing_raw_evidence():
    item = Evidence.from_hit("Tag: <think>spoken literally</think>", "chunk", {"source": "a.txt"})
    row = cite(item.prompt_record())
    raw = json.dumps(answered([row])) + "<think>provider analysis</think>"
    result = validate_answer(raw, [item])
    assert result.status == "answered"
    assert result.citations[0].quote == item.text
