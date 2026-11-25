import pytest

from evaluation.deepseek_smoke import QUERY_IDS, safe_text, single_request


def test_deepseek_budget_records_before_dispatch_and_rejects_duplicates():
    report = {"generated_requests": 0}
    events = []

    class LocalRecorder:
        def post(self, url, **kwargs):
            assert kwargs["allow_redirects"] is False
            assert kwargs["timeout"] == (10, 60)
            events.append("post")

    def checkpoint():
        events.append(("checkpoint", report["generated_requests"]))

    for query_id in QUERY_IDS:
        row = {"query_id": query_id, "api_requested": False}
        send = single_request(LocalRecorder(), report, row, checkpoint)
        params = {"data": b"synthetic", "headers": {}, "timeout": 180}
        with pytest.raises(RuntimeError, match="budget or URL"):
            send("https://example.test/chat/completions", **params)
        send("https://api.deepseek.com/chat/completions", **params)
        with pytest.raises(RuntimeError, match="budget or URL"):
            send("https://api.deepseek.com/chat/completions", **params)

    assert events == [("checkpoint", 1), "post", ("checkpoint", 2), "post",
                      ("checkpoint", 3), "post"]


def test_deepseek_user_visible_text_redacts_sensitive_tokens():
    assert safe_text("ordinary answer", "dummy-secret") == "ordinary answer"
    assert "dummy-secret" not in safe_text("value dummy-secret", "dummy-secret")
    assert "placeholder" not in safe_text("Authorization: placeholder", "dummy-secret")
    assert "opaque-value" not in safe_text("Bearer opaque-value", "dummy-secret")
