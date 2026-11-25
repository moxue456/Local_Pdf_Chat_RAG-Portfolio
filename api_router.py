"""
REST API 模块（使用FastAPI实现）
"""
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dataclasses import asdict
from typing import Dict, Any, List, Optional
import logging
import asyncio
from contextlib import asynccontextmanager
from version import __version__

# 从重构后的模块导入
from config import SILICONFLOW_API_KEY, MAGICK_API_KEY, is_configured_api_key
from core.evidence import CitationCheck, Evidence, render_answer
from core.generator import query_answer_result
from core.knowledge_base import (MAX_UPLOAD_BYTES, UploadError, index_snapshot,
                                 ingest_documents, validate_filename)
from features.web_search import check_serpapi_key
from utils.network import is_port_available

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger("rag-api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("API 服务启动")
    yield
    logger.info("API 服务已关闭")


app = FastAPI(
    title="本地RAG API服务",
    description="提供基于本地大模型、云端模型服务和SERPAPI的文档问答API接口",
    version=__version__,
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], allow_credentials=True,
    allow_methods=["*"], allow_headers=["*"],
)


class QuestionRequest(BaseModel):
    question: str
    enable_web_search: bool = False
    model_choice: str = "siliconflow"
    include_candidates: bool = False


class AnswerResponse(BaseModel):
    answer: str
    sources: List[Dict[str, Any]]
    metadata: Dict[str, Any]
    status: str
    citation_checks: list[CitationCheck]
    candidate_evidence: list[Evidence] | None = None


class FileProcessResult(BaseModel):
    status: str
    message: str
    file_info: Optional[Dict[str, Any]] = None


@app.post("/api/upload", response_model=FileProcessResult)
async def upload_file(file: UploadFile = File(...)):
    """Validate and index the existing multipart stream."""
    try:
        filename = (file.filename or "").replace("\\", "/").rsplit("/", 1)[-1]
        validate_filename(filename)
        if file.size is not None and file.size > MAX_UPLOAD_BYTES:
            raise UploadError("单个文件不能超过 25 MiB", 413)
        # Wait for the worker on cancellation before closing its input stream.
        worker = asyncio.create_task(asyncio.to_thread(ingest_documents, [(file.file, filename)]))
        try:
            results = await asyncio.shield(worker)
        except asyncio.CancelledError:
            await asyncio.gather(worker, return_exceptions=True)
            raise
        _, chunks = results[0]
        return {
            "status": "success",
            "message": f"成功处理 {chunks} 个文本块",
            "file_info": {"filename": filename, "chunks": chunks},
        }
    except UploadError as error:
        raise HTTPException(error.status_code, str(error)) from None
    except Exception as error:
        logger.error("文件处理失败 (%s)", type(error).__name__)
        raise HTTPException(500, "文档处理失败") from None
    finally:
        await file.close()


@app.post("/api/ask", response_model=AnswerResponse)
async def ask_question(req: QuestionRequest):
    """问答接口"""
    if not req.question:
        raise HTTPException(400, "问题不能为空")
    try:
        result = await asyncio.to_thread(query_answer_result, req.question,
                                         req.enable_web_search, req.model_choice)
        return {
            "answer": render_answer(result),
            "sources": [{**asdict(citation.evidence), "quote": citation.quote}
                        for citation in result.citations],
            "metadata": {"enable_web_search": req.enable_web_search, "model": req.model_choice},
            "status": result.status,
            "citation_checks": result.citation_checks,
            "candidate_evidence": result.candidate_evidence if req.include_candidates else None,
        }
    except Exception as e:
        logger.error("问答失败 (%s)", type(e).__name__)
        raise HTTPException(500, "问答处理失败") from None


@app.get("/api/status")
async def check_status():
    vector_store, _ = index_snapshot()
    return {
        "status": "healthy",
        "siliconflow_configured": is_configured_api_key(SILICONFLOW_API_KEY),
        "magick_configured": is_configured_api_key(MAGICK_API_KEY),
        "serpapi_configured": check_serpapi_key(),
        "vector_store_ready": vector_store.is_ready,
        "total_chunks": vector_store.total_chunks,
        "version": __version__
    }


if __name__ == "__main__":
    import uvicorn
    port = next((p for p in [17995, 17996, 17997, 17998, 17999] if is_port_available(p)), 17995)
    logger.info(f"启动API服务，端口: {port}")
    uvicorn.run(app, host="0.0.0.0", port=port)
