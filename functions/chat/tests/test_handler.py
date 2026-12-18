"""chat handler tests with fake AWS clients (no network)."""

import importlib
import json
import sys
from pathlib import Path

import pytest
from botocore.exceptions import ClientError

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "functions" / "chat"), str(ROOT / "core"), str(ROOT / "core" / "tests")]

from fake_table import FakeTable as FakeUsersTable  # noqa: E402  (needs the path above)
from wildcatpath_core.store import UserStore  # noqa: E402


@pytest.fixture
def chat(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("KNOWLEDGE_BASE_ID", "KB123")
    monkeypatch.setenv("USAGE_TABLE", "usage")
    monkeypatch.setenv("USERS_TABLE", "users")
    monkeypatch.setenv("SETTINGS_PREFIX", "/wildcatpath/chat/")
    monkeypatch.setenv("USER_DAILY_LIMIT", "2")
    monkeypatch.setenv("GLOBAL_DAILY_LIMIT", "100")
    handler = importlib.reload(importlib.import_module("handler"))

    counts = {}

    class FakeTable:
        def update_item(self, Key, ExpressionAttributeValues, **kwargs):
            key = Key["pk"]
            if ":minus" in ExpressionAttributeValues:  # refund_update
                if counts.get(key, 0) <= 0:
                    raise ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "UpdateItem")
                counts[key] -= 1
                return
            limit = ExpressionAttributeValues[":limit"]
            if counts.get(key, 0) >= limit:
                raise ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "UpdateItem")
            counts[key] = counts.get(key, 0) + 1

    class FakeReply:
        answer = "Tuition is $7,268 per term [1]."
        sources = []
        facts = {}

    calls = []

    def fake_answer(*args, **kwargs):
        calls.append(kwargs)
        return handler.next_reply

    monkeypatch.setattr(handler, "table", FakeTable())
    monkeypatch.setattr(handler, "load_settings", lambda: {
        "provider": "openai", "model_id": "m", "base_url": "https://x", "api_key": "k"})
    monkeypatch.setattr(handler, "kb_search", lambda kb, year: None)
    monkeypatch.setattr(handler, "make_complete", lambda **s: None)
    monkeypatch.setattr(handler, "answer_question", fake_answer)
    monkeypatch.setattr(handler, "store", UserStore(FakeUsersTable()))
    handler.next_reply = FakeReply()
    handler.FakeReply = FakeReply
    handler.calls = calls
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
                                  {"question": "q", "catalog_year": "2024-25"},
                                  {"question": "q", "conversation_id": "../other"}])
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
    for name, value in {"KNOWLEDGE_BASE_ID": "KB", "USAGE_TABLE": "t", "USERS_TABLE": "u",
                        "SETTINGS_PREFIX": "/p/",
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


def ask(chat, body, sub="user-1"):
    response = chat.handler(event(body, sub=sub), None)
    return response["statusCode"], json.loads(response["body"])


def test_first_question_starts_a_saved_chat_and_the_next_continues_it(chat):
    status, first = ask(chat, {"question": "How much is tuition?"})
    assert status == 200 and first["saved"] is True
    chat_id = first["conversation_id"]
    assert [c["id"] for c in chat.store.conversations("user-1")] == [chat_id]

    status, second = ask(chat, {"question": "And fees?", "conversation_id": chat_id})
    assert status == 200 and second["conversation_id"] == chat_id
    # the second call got the first question and answer as history
    assert [m["text"] for m in chat.calls[-1]["history"]] == [
        "How much is tuition?", "Tuition is $7,268 per term [1]."]
    assert len(chat.store.messages("user-1", chat_id)) == 4


def test_unknown_or_someone_elses_chat_is_404(chat):
    _, mine = ask(chat, {"question": "q"}, sub="user-1")
    status, _ = ask(chat, {"question": "q", "conversation_id": mine["conversation_id"]}, sub="user-2")
    assert status == 404


def test_facts_are_remembered_and_used_next_time(chat):
    chat.next_reply = chat.FakeReply()
    chat.next_reply.facts = {"major": "Computer Science", "catalog_year": "2026-2027"}
    _, body = ask(chat, {"question": "I'm a CS major on the 2026-27 catalog"})
    assert body["remembered"] == {"major": "Computer Science", "catalog_year": "2026-2027"}

    chat.next_reply = chat.FakeReply()
    years = []
    chat.kb_search = lambda kb, year: years.append(year)
    ask(chat, {"question": "What do I need to graduate?"})
    assert chat.calls[-1]["memory"]["major"]["value"] == "Computer Science"
    assert years == ["2026-2027"]  # the remembered catalog year picks the catalog


def test_memory_off_means_nothing_remembered_or_sent(chat):
    chat.store.save_memory("user-1", {"major": {"value": "Biology", "said_at": "t"}})
    chat.store.set_memory_enabled("user-1", False)
    chat.next_reply.facts = {"major": "Computer Science"}
    _, body = ask(chat, {"question": "I'm a CS major"})
    assert body["remembered"] == {}
    assert chat.calls[-1]["memory"] == {}
    assert chat.store.profile("user-1")["memory"]["major"]["value"] == "Biology"  # kept, not used


def test_answer_still_returned_when_saving_fails(chat, monkeypatch):
    def broken(*a, **k):
        raise RuntimeError("table down")

    monkeypatch.setattr(chat.store, "save_turn", broken)
    status, body = ask(chat, {"question": "q"})
    assert status == 200 and body["saved"] is False and body["answer"]


def test_failed_answer_does_not_use_up_a_question(chat, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("model down")

    monkeypatch.setattr(chat, "answer_question", boom)
    for _ in range(3):
        assert chat.handler(event({"question": "q"}), None)["statusCode"] == 502
    assert all(n == 0 for n in chat.counts.values())


def test_global_limit_does_not_use_up_the_students_question(chat, monkeypatch):
    monkeypatch.setattr(chat, "GLOBAL_DAILY_LIMIT", 0 + 1)
    assert chat.handler(event({"question": "q"}), None)["statusCode"] == 200
    response = chat.handler(event({"question": "q"}, sub="user-2"), None)
    assert response["statusCode"] == 429
    assert "busy" in json.loads(response["body"])["error"]
    assert chat.counts.get(next(k for k in chat.counts if "user-2" in k), 0) == 0
