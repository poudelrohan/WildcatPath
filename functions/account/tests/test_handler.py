"""account handler tests with an in-memory table (no network)."""

import importlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path[:0] = [str(ROOT / "functions" / "account"), str(ROOT / "core"), str(ROOT / "core" / "tests")]

from fake_table import FakeTable  # noqa: E402  (needs the path above)
from wildcatpath_core.store import UserStore, new_conversation_id  # noqa: E402

NOW = datetime(2026, 12, 18, 14, 0, tzinfo=timezone.utc)


@pytest.fixture
def account(monkeypatch):
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("USERS_TABLE", "users")
    sys.modules.pop("handler", None)  # the chat Lambda's tests use the same module name
    handler = importlib.import_module("handler")
    monkeypatch.setattr(handler, "store", UserStore(FakeTable()))
    return handler


def call(account, route, chat_id=None, body=None, sub="alice"):
    event = {
        "routeKey": route,
        "pathParameters": {"id": chat_id} if chat_id else None,
        "body": json.dumps(body) if body is not None else None,
        "requestContext": {"authorizer": {"jwt": {"claims": {"sub": sub}}}} if sub else {},
    }
    response = account.handler(event, None)
    return response["statusCode"], json.loads(response["body"])


def a_chat(account, sub="alice", question="q"):
    chat_id = new_conversation_id(NOW)
    account.store.save_turn(sub, chat_id, question, "a", [], NOW)
    return chat_id


def test_no_token_is_401(account):
    assert call(account, "GET /conversations", sub=None)[0] == 401


def test_list_and_open_a_chat(account):
    chat_id = a_chat(account, question="How much is tuition?")
    status, body = call(account, "GET /conversations")
    assert status == 200 and [c["title"] for c in body["conversations"]] == ["How much is tuition?"]
    status, body = call(account, "GET /conversations/{id}", chat_id)
    assert status == 200 and [m["role"] for m in body["messages"]] == ["student", "wildcatpath"]


def test_someone_elses_or_made_up_chat_is_404(account):
    chat_id = a_chat(account, sub="bob")
    assert call(account, "GET /conversations/{id}", chat_id)[0] == 404
    assert call(account, "DELETE /conversations/{id}", chat_id)[0] == 404
    assert call(account, "GET /conversations/{id}", "USER#bob")[0] == 404
    assert len(account.store.conversations("bob")) == 1  # bob's chat is untouched


def test_delete_one_and_all_chats_keep_memory(account):
    first, second = a_chat(account), a_chat(account)
    account.store.save_memory("alice", {"major": {"value": "CS", "said_at": "t"}})
    assert call(account, "DELETE /conversations/{id}", first)[0] == 200
    assert [c["id"] for c in account.store.conversations("alice")] == [second]
    assert call(account, "DELETE /conversations")[0] == 200
    assert account.store.conversations("alice") == []
    assert call(account, "GET /memory")[1]["memory"]["major"]["value"] == "CS"


def test_memory_view_set_forget_and_switch(account):
    status, body = call(account, "GET /memory")
    assert status == 200 and body == {"memory": {}, "enabled": True}

    _, body = call(account, "PATCH /memory", body={"set": {"major": "Computer Science", "gpa": 9.9}})
    assert body["memory"]["major"]["value"] == "Computer Science"
    assert "gpa" not in body["memory"]  # invalid values are dropped, as for the model

    _, body = call(account, "PATCH /memory", body={"forget": [{"field": "major"}], "enabled": False})
    assert body == {"memory": {}, "enabled": False}


@pytest.mark.parametrize("body", [{}, {"enabled": "yes"}, "not json"])
def test_bad_memory_edits_are_400(account, body):
    event_body = body
    if body == "not json":
        response = account.handler({"routeKey": "PATCH /memory", "body": "not json",
                                    "requestContext": {"authorizer": {"jwt": {"claims": {"sub": "a"}}}}}, None)
        assert response["statusCode"] == 400
        return
    assert call(account, "PATCH /memory", body=event_body)[0] == 400


def test_delete_memory_keeps_chats(account):
    a_chat(account)
    account.store.save_memory("alice", {"major": {"value": "CS", "said_at": "t"}})
    assert call(account, "DELETE /memory")[0] == 200
    assert account.store.profile("alice")["memory"] == {}
    assert len(account.store.conversations("alice")) == 1


def test_delete_everything_leaves_other_students_alone(account):
    a_chat(account)
    a_chat(account, sub="bob")
    account.store.save_memory("alice", {"major": {"value": "CS", "said_at": "t"}})
    assert call(account, "DELETE /me")[0] == 200
    assert not [k for k in account.store.table.items if k[0] == "USER#alice"]
    assert len(account.store.conversations("bob")) == 1


def test_unknown_route_is_404(account):
    assert call(account, "POST /memory")[0] == 404
