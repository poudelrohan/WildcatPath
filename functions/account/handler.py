"""account Lambda: saved chats and memory, signed-in users only (ADR 0005).

    GET    /conversations          your chats, most recently used first
    GET    /conversations/{id}     one chat's messages
    DELETE /conversations/{id}     delete one chat (memory kept)
    DELETE /conversations          delete all chats (memory kept)
    GET    /memory                 what WildcatPath remembers, and whether memory is on
    PATCH  /memory                 {"enabled": bool}, {"set": {facts}}, {"forget": [...]}
    DELETE /memory                 forget everything remembered (chats kept)
    DELETE /me                     delete memory and every chat

Every route reads the student's id ("sub") from the token API Gateway already
checked, so a student can only ever reach their own items. This Lambda can
only touch the users table: no Knowledge Base, model or settings access.
"""

import json
import logging
import os
from datetime import datetime, timezone

import boto3

from wildcatpath_core.memory import clean_facts, forget_facts, merge_facts
from wildcatpath_core.store import UserStore, is_conversation_id

log = logging.getLogger()
log.setLevel(logging.INFO)

store = UserStore(boto3.resource("dynamodb").Table(os.environ["USERS_TABLE"]))


def handler(event, context):
    try:
        user = event["requestContext"]["authorizer"]["jwt"]["claims"]["sub"]
    except (KeyError, TypeError):
        return reply(401, {"error": "Please sign in."})

    route = event.get("routeKey", "")
    chat_id = (event.get("pathParameters") or {}).get("id")
    if chat_id is not None and not is_conversation_id(chat_id):
        return reply(404, {"error": "No such chat."})

    try:
        body = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return reply(400, {"error": "The request body must be JSON."})

    try:
        response = ROUTES[route](user, chat_id, body) if route in ROUTES else None
    except Exception:
        log.exception("account request failed")
        return reply(500, {"error": "Something went wrong. Try again in a minute."})
    if response is None:
        return reply(404, {"error": "Not found."})
    log.info(json.dumps({"route": route, "status": response["statusCode"]}))  # never content
    return response


def list_chats(user, _chat_id, _body):
    return reply(200, {"conversations": store.conversations(user)})


def open_chat(user, chat_id, _body):
    conversation = store.conversation(user, chat_id)
    if not conversation:
        return reply(404, {"error": "No such chat."})
    return reply(200, {"conversation": conversation, "messages": store.messages(user, chat_id)})


def delete_chat(user, chat_id, _body):
    if not store.conversation(user, chat_id):
        return reply(404, {"error": "No such chat."})
    store.delete_conversation(user, chat_id)
    return reply(200, {"deleted": "chat"})


def delete_all_chats(user, _chat_id, _body):
    store.delete_all_conversations(user)
    return reply(200, {"deleted": "all chats"})


def get_memory(user, _chat_id, _body):
    profile = store.profile(user)
    return reply(200, {"memory": profile["memory"], "enabled": profile["memory_enabled"]})


def edit_memory(user, _chat_id, body):
    if not isinstance(body, dict) or not ({"enabled", "set", "forget"} & set(body)):
        return reply(400, {"error": 'Send "enabled", "set" or "forget".'})
    if "enabled" in body and not isinstance(body["enabled"], bool):
        return reply(400, {"error": '"enabled" must be true or false.'})

    profile = store.profile(user)
    memory = profile["memory"]
    if "forget" in body:
        memory = forget_facts(memory, body["forget"])
    if "set" in body:
        # Checked exactly like model output, so the page can't save junk either.
        memory = merge_facts(memory, clean_facts(body["set"]), datetime.now(timezone.utc).isoformat())
    if memory != profile["memory"]:
        store.save_memory(user, memory)
    if "enabled" in body:
        store.set_memory_enabled(user, body["enabled"])
    return get_memory(user, None, None)


def delete_memory(user, _chat_id, _body):
    store.clear_memory(user)
    return reply(200, {"deleted": "memory"})


def delete_everything(user, _chat_id, _body):
    store.delete_everything(user)
    return reply(200, {"deleted": "everything"})


ROUTES = {
    "GET /conversations": list_chats,
    "GET /conversations/{id}": open_chat,
    "DELETE /conversations/{id}": delete_chat,
    "DELETE /conversations": delete_all_chats,
    "GET /memory": get_memory,
    "PATCH /memory": edit_memory,
    "DELETE /memory": delete_memory,
    "DELETE /me": delete_everything,
}


def reply(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }
