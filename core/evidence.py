"""Evidence identity and deterministic citation validation."""

import json
import re
from dataclasses import asdict, dataclass, field
from hashlib import sha256
from typing import Literal


@dataclass(frozen=True)
class Evidence:
    evidence_id: str
    type: Literal["本地文档", "网络来源"]
    text: str
    document_id: str | None = None
    chunk_id: str | None = None
    filename: str | None = None
    page: int | None = None
    location: str | None = None
    url: str | None = None
    title: str | None = None
    timestamp: str | None = None

    @classmethod
    def from_hit(cls, text, chunk_id, metadata):
        if metadata.get("source") == "web":
            url = metadata.get("url") or None
            title = metadata.get("title") or None
            key = json.dumps(["web", url, title, text], ensure_ascii=False)
            return cls(_evidence_id(key), "网络来源", text, url=url, title=title,
                       timestamp=metadata.get("timestamp"))

        key = json.dumps(["local", chunk_id, text], ensure_ascii=False)
        return cls(_evidence_id(key), "本地文档", text, metadata.get("doc_id"), chunk_id,
                   metadata.get("source"), metadata.get("page"), metadata.get("location"))

    def prompt_record(self):
        return {key: value for key, value in asdict(self).items() if value is not None}


def _evidence_id(key):
    return f"ev_{sha256(key.encode('utf-8')).hexdigest()[:24]}"


@dataclass(frozen=True)
class CitationCheck:
    evidence_id: str | None
    id_valid: bool
    quote_matches: bool | None
    supports_claim: Literal["not_assessed"] = "not_assessed"


@dataclass(frozen=True)
class Citation:
    evidence: Evidence
    quote: str


@dataclass
class AnswerResult:
    answer: str
    status: Literal["answered", "refused", "unverified", "error"]
    candidate_evidence: list[Evidence] = field(default_factory=list)
    citations: list[Citation] = field(default_factory=list)
    citation_checks: list[CitationCheck] = field(default_factory=list)
    error_code: str | None = None


_REFUSAL = "现有证据不足，无法回答该问题。"
_REASONING = re.compile(r"<think>.*?</think>", re.DOTALL)
_ID = re.compile(r"ev_[a-f0-9]{24}")
# Source labels are rendered from accepted citations.
_SOURCE_MARKER = re.compile(
    r"\[(?:本地文档|网络来源)\s*[:：]|\bev_[a-f0-9]{24}\b"
    r"|^\s*(?:#{1,6}\s*)?(?:来源|参考来源)\s*[:：]",
    re.MULTILINE,
)


def _decode_model_json(raw_answer):
    text = raw_answer.strip()
    if text.startswith("<think>"):
        text = _REASONING.sub("", text, count=1).lstrip()
    payload, end = json.JSONDecoder().raw_decode(text)
    trailing = text[end:].strip()
    if trailing and not _REASONING.fullmatch(trailing):
        raise ValueError("Unexpected content after JSON object")
    return payload


def validate_answer(raw_answer, candidates):
    available = {item.evidence_id: item for item in candidates}
    try:
        payload = _decode_model_json(raw_answer)
    except (AttributeError, TypeError, ValueError):
        return AnswerResult("回答格式无法校验，请重试。", "error", candidates,
                            error_code="invalid_json")

    if not isinstance(payload, dict):
        return AnswerResult("回答格式无法校验，请重试。", "error", candidates,
                            error_code="invalid_schema")

    attempts = payload.get("citations")
    if not isinstance(attempts, list):
        return AnswerResult("回答格式无法校验，请重试。", "error", candidates,
                            error_code="invalid_schema")
    checks, verified = [], []
    seen = set()
    for attempt in attempts:
        evidence_id = attempt.get("evidence_id") if isinstance(attempt, dict) else None
        quote = attempt.get("quote") if isinstance(attempt, dict) else None
        evidence_id = evidence_id if isinstance(evidence_id, str) and _ID.fullmatch(evidence_id) else None
        evidence = available.get(evidence_id)
        matches = None if evidence is None else (
            isinstance(quote, str) and bool(quote.strip()) and quote in evidence.text
        )
        checks.append(CitationCheck(evidence_id, evidence is not None, matches))
        if matches and (evidence_id, quote) not in seen:
            verified.append(Citation(evidence, quote))
            seen.add((evidence_id, quote))

    status, answer = payload.get("status"), payload.get("answer")
    if status == "refused":
        if attempts:
            return AnswerResult("拒答格式无法校验，请重试。", "error", candidates,
                                citation_checks=checks, error_code="invalid_schema")
        return AnswerResult(_REFUSAL, "refused", candidates)
    if status != "answered" or not isinstance(answer, str) or not answer.strip():
        return AnswerResult("回答格式无法校验，请重试。", "error", candidates,
                                citation_checks=checks, error_code="invalid_schema")
    if not verified or any(not check.quote_matches for check in checks) or _SOURCE_MARKER.search(answer):
        return AnswerResult("回答中的引用未通过校验，请重试。", "unverified", candidates,
                            citation_checks=checks)
    return AnswerResult(answer.strip(), "answered", candidates, verified, checks)


def render_answer(result):
    """Keep text-only clients and the chat component compatible."""
    if not result.citations:
        return result.answer
    sources = []
    for item in result.citations:
        evidence = item.evidence
        if evidence.type == "网络来源":
            url = f" (URL: {evidence.url})" if evidence.url else ""
            label = f"[网络来源: {evidence.title or '网页'}]{url}"
        else:
            location = evidence.location or (f"第 {evidence.page} 页" if evidence.page else "未知位置")
            label = f"[本地文档: {evidence.filename or '文档'}, {location}]"
        if label not in sources:
            sources.append(label)
    return result.answer + "\n\n来源\n\n" + "\n\n".join(sources)
