"""Integration tests using real parsers and indexes with deterministic embeddings."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from threading import Event

import numpy as np
import pytest
import httpx
from fastapi import HTTPException
from starlette.datastructures import UploadFile

from api_router import app, upload_file
from core import knowledge_base as kb
from core.bm25_index import BM25IndexManager
from core.generator import _build_context
from core.vector_store import VectorStore


@pytest.fixture(autouse=True)
def isolated_store(monkeypatch):
    monkeypatch.setattr(kb, "vector_store", VectorStore())
    monkeypatch.setattr(kb, "bm25_manager", BM25IndexManager())
    monkeypatch.setattr(
        kb, "encode_texts",
        lambda texts, **kwargs: np.arange(len(texts) * 2, dtype="float32").reshape(-1, 2),
    )


def post_upload(filename, content):
    async def request():
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),
                                     base_url="http://testserver") as client:
            return await client.post("/api/upload", files={"file": (filename, content)})

    return asyncio.run(request())


def synthetic_pdf():
    stream = b"BT /F1 12 Tf 10 50 Td (Hydraulic pump) Tj ET"
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 200 100] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(stream)} >>\nstream\n".encode() + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    pdf = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, obj in enumerate(objects, 1):
        offsets.append(len(pdf))
        pdf.extend(f"{number} 0 obj\n".encode() + obj + b"\nendobj\n")
    xref = len(pdf)
    pdf.extend(f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode())
    for offset in offsets:
        pdf.extend(f"{offset:010d} 00000 n \n".encode())
    pdf.extend(f"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
    return bytes(pdf)


def office_bytes(extension):
    output = BytesIO()
    if extension == "docx":
        from docx import Document

        doc = Document()
        doc.add_paragraph("Hydraulic pump")
    elif extension == "xlsx":
        from openpyxl import Workbook

        doc = Workbook()
        doc.active.title = "Components"
        doc.active.append(["Part"])
        doc.active.append(["Hydraulic pump"])
    else:
        from pptx import Presentation
        from pptx.util import Inches

        doc = Presentation()
        slide = doc.slides.add_slide(doc.slide_layouts[6])
        slide.shapes.add_textbox(Inches(1), Inches(1), Inches(5), Inches(1)).text = "Hydraulic pump"
    doc.save(output)
    return output.getvalue()


@pytest.mark.parametrize(("extension", "location", "page"), [
    ("pdf", "第 1 页", 1),
    ("txt", "全文", None),
    ("md", "全文", None),
    ("docx", "第 1 段", None),
    ("xlsx", "工作表 Components", None),
    ("pptx", "第 1 张幻灯片", None),
])
def test_upload_to_located_chunk(extension, location, page):
    filename = f"manual.{extension}"
    if extension == "pdf":
        content = synthetic_pdf()
    elif extension in ("txt", "md"):
        content = b"Hydraulic pump"
    else:
        content = office_bytes(extension)
    response = post_upload(filename, content)
    assert response.status_code == 200, response.text
    assert response.json()["file_info"] == {"filename": filename, "chunks": 1}
    dense, sparse = kb.index_snapshot()
    documents, ids, metadata = dense.search(np.array([[0, 1]], dtype="float32"))
    assert "Hydraulic pump" in documents[0]
    assert list(sparse.doc_mapping.values()) == ids
    assert metadata[0]["source"] == filename
    assert metadata[0]["location"] == location
    assert metadata[0]["page"] == page
    context, _ = _build_context(documents, ids, metadata, False)
    assert f"{filename}, {location}" in context


@pytest.mark.parametrize("content", [b"", b"   \n", b"\xff"])
def test_empty_or_invalid_upload_retains_active_knowledge_base(content):
    kb.ingest_documents([(BytesIO(b"Previous text"), "old.txt")])
    before, _ = kb.index_snapshot()
    response = post_upload("bad.txt", content)
    assert response.status_code == 422
    assert kb.index_snapshot()[0].id_order == before.id_order


def test_failed_second_index_keeps_both_indexes_and_closes_file(monkeypatch, caplog):
    kb.ingest_documents([(BytesIO(b"Previous text"), "old.txt")])
    before_dense, before_sparse = kb.index_snapshot()

    def fail(*args):
        raise RuntimeError("private payload")

    monkeypatch.setattr(BM25IndexManager, "build_index", fail)
    file = UploadFile(BytesIO(b"New text"), filename="new.txt")

    with pytest.raises(HTTPException) as failure:
        asyncio.run(upload_file(file))
    assert failure.value.status_code == 500
    assert "private payload" not in failure.value.detail
    assert "private payload" not in caplog.text
    assert file.file.closed
    after_dense, after_sparse = kb.index_snapshot()
    assert after_dense.index is before_dense.index
    assert after_sparse.bm25_index is before_sparse.bm25_index


def test_repeated_upload_replaces_both_indexes_and_old_snapshot_remains_readable():
    for content in (b"Old text", b"New text"):
        kb.ingest_documents([(BytesIO(content), "manual.txt")])
        if content == b"Old text":
            old_dense, old_sparse = kb.index_snapshot()

    dense, sparse = kb.index_snapshot()
    assert dense.total_chunks == 1
    assert len(sparse.raw_corpus) == 1
    assert list(dense.contents_map.values()) == sparse.raw_corpus == ["New text"]
    assert dense.id_order == list(sparse.doc_mapping.values())
    assert old_dense.id_order == list(old_sparse.doc_mapping.values())
    assert list(old_dense.contents_map.values()) == ["Old text"]


def test_rejects_unsupported_and_oversized_files(monkeypatch):
    assert post_upload("bad.bin", b"abc").status_code == 415
    monkeypatch.setattr(kb, "MAX_UPLOAD_BYTES", 2)
    assert post_upload("big.txt", b"abc").status_code == 413
    assert not kb.index_snapshot()[0].is_ready


def test_gradio_upload_uses_shared_ingestion(tmp_path):
    from types import SimpleNamespace
    from rag_demo import process_multiple_files

    path = tmp_path / "manual.txt"
    path.write_text("Hydraulic pump", encoding="utf-8")
    message, files = process_multiple_files([SimpleNamespace(name=str(path))], progress=None)
    assert "成功处理 1 个文本块" in message
    assert files == ["📄 manual.txt"]
    assert kb.index_snapshot()[0].total_chunks == 1



def test_reader_sees_old_pair_during_concurrent_replacement(monkeypatch):
    kb.ingest_documents([(BytesIO(b"Old text"), "old.txt")])
    building, resume = Event(), Event()
    original = BM25IndexManager.build_index

    def pause_sparse_build(self, documents, ids):
        building.set()
        assert resume.wait(5)
        return original(self, documents, ids)

    monkeypatch.setattr(BM25IndexManager, "build_index", pause_sparse_build)
    with ThreadPoolExecutor(max_workers=1) as executor:
        future = executor.submit(kb.ingest_documents, [(BytesIO(b"New text"), "new.txt")])
        try:
            assert building.wait(5)
            dense, sparse = kb.index_snapshot()
            assert list(dense.contents_map.values()) == sparse.raw_corpus == ["Old text"]
            assert dense.id_order == list(sparse.doc_mapping.values())
        finally:
            resume.set()
        future.result(timeout=5)
    dense, sparse = kb.index_snapshot()
    assert list(dense.contents_map.values()) == sparse.raw_corpus == ["New text"]
    assert dense.id_order == list(sparse.doc_mapping.values())



def test_blank_excel_retains_previous_knowledge_base():
    from openpyxl import Workbook

    kb.ingest_documents([(BytesIO(b"Previous text"), "old.txt")])
    output = BytesIO()
    Workbook().save(output)
    assert post_upload("blank.xlsx", output.getvalue()).status_code == 422
    assert list(kb.index_snapshot()[0].contents_map.values()) == ["Previous text"]
