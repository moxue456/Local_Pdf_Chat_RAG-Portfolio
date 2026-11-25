"""Build and publish matching dense and sparse indexes for one upload batch."""

from copy import copy
from pathlib import Path
from threading import Lock
from hashlib import sha256

from core.bm25_index import BM25IndexManager, bm25_manager
from core.document_loader import SUPPORTED_EXTENSIONS, extract_text
from core.embeddings import encode_texts
from core.text_splitter import split_text
from core.vector_store import VectorStore, vector_store


MAX_UPLOAD_BYTES = 25 * 1024 * 1024
_snapshot_lock = Lock()


class UploadError(ValueError):
    def __init__(self, message, status_code=422):
        super().__init__(message)
        self.status_code = status_code


def index_snapshot():
    """Capture both indexes without holding a lock during retrieval."""
    with _snapshot_lock:
        return copy(vector_store), copy(bm25_manager)


def validate_filename(filename):
    if not filename or Path(filename).suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise UploadError("不支持的文档格式", 415)


def _file_size(file):
    if isinstance(file, (str, Path)):
        return Path(file).stat().st_size
    size = file.seek(0, 2)
    file.seek(0)
    return size


def _document_id(file, filename):
    digest = sha256(filename.encode("utf-8") + bytes(1))
    stream = Path(file).open("rb") if isinstance(file, (str, Path)) else file
    try:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    finally:
        if stream is file:
            stream.seek(0)
        else:
            stream.close()
    return f"doc_{digest.hexdigest()}"


def ingest_documents(files, progress=None):
    """Replace the active knowledge base only after the entire batch succeeds."""
    chunks, chunk_ids, metadata, file_results = [], [], [], []
    seen_documents = set()
    for file, filename in files:
        validate_filename(filename)
        size = _file_size(file)
        if size > MAX_UPLOAD_BYTES:
            raise UploadError("单个文件不能超过 25 MiB", 413)
        if not size:
            raise UploadError("文档内容为空")
        document_id = _document_id(file, filename)
        if document_id in seen_documents:
            continue
        seen_documents.add(document_id)
        try:
            parts = split_text(extract_text(file, filename))
        except ImportError:
            raise
        except Exception:
            raise UploadError("无法解析文档，请检查格式和文件内容") from None
        if not parts:
            raise UploadError("文档没有可索引的文本")

        for number, part in enumerate(parts):
            chunks.append(part.text)
            chunk_ids.append(f"{document_id}_chunk_{number}")
            metadata.append({
                "source": filename, "doc_id": document_id,
                "page": part.page, "location": part.location,
            })
        file_results.append((filename, len(parts)))

    if not chunks:
        raise UploadError("请选择要上传的文件")
    if progress:
        progress(0.8, desc="生成文本嵌入...")
    embeddings = encode_texts(chunks, show_progress=True)
    dense, sparse = VectorStore(), BM25IndexManager()
    if progress:
        progress(0.9, desc="构建检索索引...")
    dense.build_index(chunks, chunk_ids, metadata, embeddings)
    sparse.build_index(chunks, chunk_ids)

    with _snapshot_lock:
        vector_store.__dict__ = dense.__dict__
        bm25_manager.__dict__ = sparse.__dict__
    return file_results
