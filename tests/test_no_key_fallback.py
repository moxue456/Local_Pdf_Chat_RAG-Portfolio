from core.llm_client import _call_openai_compatible_api


def test_cloud_provider_fails_cleanly_without_api_key(monkeypatch):
    def unexpected_network_call(*args, **kwargs):
        raise AssertionError("a missing API key must not trigger an HTTP request")

    monkeypatch.setattr("core.llm_client.requests.post", unexpected_network_call)

    result = _call_openai_compatible_api(
        provider_name="Test Provider",
        api_key=None,
        api_url="https://example.com/v1",
        model_name="example-model",
        prompt="hello",
    )

    assert "未配置 Test Provider API Key" in result



def test_web_search_failure_does_not_log_credentials(monkeypatch, caplog):
    import requests
    from features import web_search

    monkeypatch.setattr(web_search, "SERPAPI_KEY", "test-only-marker")

    def fail(*args, **kwargs):
        raise requests.HTTPError("private URL api_key=test-only-marker")

    monkeypatch.setattr(web_search.requests, "get", fail)
    assert web_search.serpapi_search("question") == []
    assert "HTTPError" in caplog.text
    assert "test-only-marker" not in caplog.text
