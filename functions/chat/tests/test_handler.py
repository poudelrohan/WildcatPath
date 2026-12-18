"""chat handler tests with fake AWS clients (no network)."""

import importlib
import json
import sys
from pathlib import Path

import pytest
from botocore.exceptions import ClientError

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "functions" / "chat"), str(ROOT / "core")]


@pytest.fixture
def chat(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("KNOWLEDGE_BASE_ID", "KB123")
    monkeypatch.setenv("USAGE_TABLE", "usage")
    monkeypatch.setenv("SETTINGS_PREFIX", "/wildcatpath/chat/")
    monkeypatch.setenv("USER_DAILY_LIMIT", "2")
    monkeypatch.setenv("GLOBAL_DAILY_LIMIT", "100")
    handler = importlib.reload(importlib.import_module("handler"))

    counts = {}

    class FakeTable:
        def update_item(self, Key, ExpressionAttributeValues, **kwargs):
            key, limit = Key["pk"], ExpressionAttributeValues[":limit"]
            if counts.get(key, 0) >= limit:
                raise ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "UpdateItem")
            counts[key] = counts.get(key, 0) + 1

    class FakeReply:
        answer = "Tuition is $7,268 per term [1]."
        sources = []

    monkeypatch.setattr(handler, "table", FakeTable())
    monkeypatch.setattr(handler, "load_settings", lambda: {
        "provider": "openai", "model_id": "m", "base_url": "https://x", "api_key": "k"})
    monkeypatch.setattr(handler, "kb_search", lambda kb, year: None)
    monkeypatch.setattr(handler, "make_complete", lambda **s: None)
    monkeypatch.setattr(handler, "answer_question", lambda *a, **k: FakeReply())
    handler.counts = counts
    return handler


def event(body, sub="user-1"):
    claims = {"sub": sub} if sub else None
    return {
        "requestContext": {"authorizer": {"jwt": {"claims": claims}}} if claims else {},
        "body": json.dumps(body) if not isinstance(body, str) else body,
    }


def test_signed_in_question_gets_an_answer(chat):
    response = chat.handler(event({"question": "How much is tuition?"}), None)
    assert response["statusCode"] == 200
    assert json.loads(response["body"])["answer"].startswith("Tuition")


def test_missing_token_claims_is_401(chat):
    assert chat.handler(event({"question": "hi"}, sub=None), None)["statusCode"] == 401


@pytest.mark.parametrize("body", [{}, {"question": "  "}, {"question": 5}, "not json",
                                  {"question": "q", "catalog_year": "2024-25"}])
def test_bad_requests_are_400(chat, body):
    assert chat.handler(event(body), None)["statusCode"] == 400


def test_third_question_in_a_day_is_429(chat):
    for _ in range(2):
        assert chat.handler(event({"question": "q"}), None)["statusCode"] == 200
    response = chat.handler(event({"question": "q"}), None)
    assert response["statusCode"] == 429
    assert "Come back tomorrow" in json.loads(response["body"])["error"]
    # another user still gets through
    assert chat.handler(event({"question": "q"}, sub="user-2"), None)["statusCode"] == 200


def test_model_failure_is_502_without_details(chat, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr(chat, "answer_question", boom)
    response = chat.handler(event({"question": "q"}), None)
    assert response["statusCode"] == 502
    assert "secret" not in response["body"]


def test_settings_load_on_first_call_even_in_a_brand_new_lambda(monkeypatch):
    """Regression: a new Lambda's clock can be under 5 minutes, which skipped loading."""
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    for name, value in {"KNOWLEDGE_BASE_ID": "KB", "USAGE_TABLE": "t", "SETTINGS_PREFIX": "/p/",
                        "USER_DAILY_LIMIT": "1", "GLOBAL_DAILY_LIMIT": "1"}.items():
        monkeypatch.setenv(name, value)
    handler = importlib.reload(importlib.import_module("handler"))
    monkeypatch.setattr(handler.time, "monotonic", lambda: 12.0)  # 12 s after the VM started

    class FakeSsm:
        calls = 0

        def get_parameters(self, Names, WithDecryption):
            FakeSsm.calls += 1
            return {"Parameters": [{"Name": "/p/provider", "Value": "openai"},
                                   {"Name": "/p/model-id", "Value": "m"}]}

    monkeypatch.setattr(handler, "ssm", FakeSsm())
    assert handler.load_settings()["provider"] == "openai"
    handler.load_settings()
    assert FakeSsm.calls == 1  # second call uses the cached values
