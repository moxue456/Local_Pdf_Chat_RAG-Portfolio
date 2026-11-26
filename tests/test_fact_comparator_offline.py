import importlib
import json

import pytest

from core import llm_client
from features.fact_comparator import compare_facts


FIRST = {"source_id": "S1", "evidence": "Rated pressure is 210 bar."}
SECOND = {"source_id": "S2", "evidence": "Rated pressure is 230 bar."}


@pytest.fixture(autouse=True)
def model_stub(monkeypatch):
    def install(output):
        def fake(prompt, model_choice):
            assert "Rated pressure is 210 bar." in prompt
            assert model_choice == "deepseek"
            return output
        monkeypatch.setattr(llm_client, "call_llm_simple", fake)

    def unexpected(*args, **kwargs):
        pytest.fail("Model call was not explicitly stubbed")

    monkeypatch.setattr(llm_client, "call_llm_simple", unexpected)
    return install


def response(status="conflict", citations=None):
    return {"status": status, "reason": "Test reason", "missing_conditions": [],
            "supporting_evidence": citations if citations is not None else []}


@pytest.mark.parametrize("status", ["conflict", "no_conflict", "needs_more_info"])
def test_accepts_legal_status_and_verbatim_quote(model_stub, status):
    payload = response(status, [{"source_id": "S1", "quote": "210 bar"}])
    model_stub(json.dumps(payload))
    assert compare_facts(FIRST, SECOND) == payload


@pytest.mark.parametrize("raw", ["not json", "[]"])
def test_rejects_invalid_json_or_root(model_stub, raw):
    model_stub(raw)
    with pytest.raises(ValueError, match="JSON"):
        compare_facts(FIRST, SECOND)


@pytest.mark.parametrize("status", ["unknown", []])
def test_rejects_illegal_status(model_stub, status):
    model_stub(json.dumps(response(status)))
    with pytest.raises(ValueError, match="状态"):
        compare_facts(FIRST, SECOND)


@pytest.mark.parametrize("field", ["status", "reason", "missing_conditions", "supporting_evidence"])
def test_rejects_missing_field(model_stub, field):
    payload = response()
    del payload[field]
    model_stub(json.dumps(payload))
    with pytest.raises(ValueError):
        compare_facts(FIRST, SECOND)


@pytest.mark.parametrize(("source_id", "quote", "message"), [
    ("S3", "210 bar", "不存在的来源"),
    ([], "210 bar", "不存在的来源"),
    ("S1", " ", "不能为空"),
    ("S1", "230 bar", "不在原文"),
])
def test_rejects_invalid_citations(model_stub, source_id, quote, message):
    model_stub(json.dumps(response(citations=[{"source_id": source_id, "quote": quote}])))
    with pytest.raises(ValueError, match=message):
        compare_facts(FIRST, SECOND)


def test_same_source_accepts_both_original_excerpts(model_stub):
    payload = response(citations=[{"source_id": "S1", "quote": quote}
                                  for quote in ("210 bar", "230 bar")])
    model_stub(json.dumps(payload))
    assert compare_facts(FIRST, dict(SECOND, source_id="S1")) == payload


def test_same_source_does_not_merge_excerpts_into_a_quote(model_stub):
    model_stub(json.dumps(response(citations=[{"source_id": "S1", "quote":
                                               FIRST["evidence"] + SECOND["evidence"]}])))
    with pytest.raises(ValueError, match="不在原文"):
        compare_facts(FIRST, dict(SECOND, source_id="S1"))


def test_live_runner_import_does_not_call_model():
    importlib.import_module("test_fact_comparator")
