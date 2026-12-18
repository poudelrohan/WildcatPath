"""chat Lambda: POST /chat behind API Gateway, signed-in users only (ADR 0004).

Request:  {"question": "How much is tuition?",
           "conversation_id": "20261218T140211-a1b2c3d4" (optional: continue a saved chat),
           "catalog_year": "2024-2025" (optional; else the one the student told us)}
Response: {"answer": "...", "sources": [{"number": 1, "url": "https://www.cookman.edu/..."}],
           "conversation_id": "...", "remembered": {facts saved from this question},
           "saved": true}
Errors:   400 bad request, 404 no such chat, 429 daily limit reached, 502 model failed.

API Gateway has already checked the Google/Cognito token before this runs; the
user's id ("sub") comes from the token's claims.

Memory and saved chats (ADR 0005): the student's memory and the chat's recent
messages go to the model; the question, the answer and any new facts are saved
in the users table. Logs still hold only lengths and timings, never text.
Thin on purpose: the chat flow is wildcatpath_core.chat, the limits are
wildcatpath_core.limits, the table is wildcatpath_core.store.
"""

import json
import logging
import os
import time
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError

from wildcatpath_core.answer import CATALOG_YEAR
from wildcatpath_core.chat import HISTORY_MESSAGES, answer_question
from wildcatpath_core.limits import counter_update, global_key, refund_update, user_key
from wildcatpath_core.memory import merge_facts
from wildcatpath_core.providers import kb_search, make_complete
from wildcatpath_core.store import UserStore, is_conversation_id, new_conversation_id

log = logging.getLogger()
log.setLevel(logging.INFO)

KNOWLEDGE_BASE_ID = os.environ["KNOWLEDGE_BASE_ID"]
USAGE_TABLE = os.environ["USAGE_TABLE"]
USERS_TABLE = os.environ["USERS_TABLE"]
SETTINGS_PREFIX = os.environ["SETTINGS_PREFIX"]  # e.g. /wildcatpath/chat/
USER_DAILY_LIMIT = int(os.environ["USER_DAILY_LIMIT"])
GLOBAL_DAILY_LIMIT = int(os.environ["GLOBAL_DAILY_LIMIT"])
SETTINGS_TTL_SECONDS = 300  # re-read SSM every 5 min, so a model switch needs no redeploy

table = boto3.resource("dynamodb").Table(USAGE_TABLE)
store = UserStore(boto3.resource("dynamodb").Table(USERS_TABLE))
ssm = boto3.client("ssm")
_settings: dict = {"loaded_at": 0.0}


class LimitReached(Exception):
    pass


def handler(event, context):
    started = time.monotonic()
    try:
        user_id = event["requestContext"]["authorizer"]["jwt"]["claims"]["sub"]
    except (KeyError, TypeError):
        return reply(401, {"error": "Please sign in."})

    try:
        body = json.loads(event.get("body") or "{}")
    except json.JSONDecodeError:
        return reply(400, {"error": "The request body must be JSON."})
    question = body.get("question")
    year = body.get("catalog_year")
    conversation_id = body.get("conversation_id")
    if not isinstance(question, str) or not question.strip():
        return reply(400, {"error": "Send a question."})
    if year is not None and (not isinstance(year, str) or not CATALOG_YEAR.fullmatch(year)):
        return reply(400, {"error": "catalog_year must look like 2024-2025."})
    if conversation_id is not None and not is_conversation_id(conversation_id):
        return reply(400, {"error": "conversation_id is not valid."})
    if conversation_id and not store.conversation(user_id, conversation_id):
        return reply(404, {"error": "That chat doesn't exist anymore. Start a new one."})

    today = datetime.now(timezone.utc).date()
    user_counter, global_counter = user_key(user_id, today), global_key(today)
    try:
        count_question(user_counter, USER_DAILY_LIMIT, today)
    except LimitReached as limit:
        return reply(429, {"error": str(limit)})
    try:
        count_question(global_counter, GLOBAL_DAILY_LIMIT, today)
    except LimitReached as limit:
        give_back(user_counter)  # the student didn't get to ask, so it doesn't count
        return reply(429, {"error": str(limit)})

    profile = store.profile(user_id)
    memory = profile["memory"] if profile["memory_enabled"] else {}
    year = year or memory.get("catalog_year", {}).get("value")
    history = store.recent_messages(user_id, conversation_id, HISTORY_MESSAGES) if conversation_id else []

    settings = load_settings()
    try:
        result = answer_question(
            question,
            search=kb_search(KNOWLEDGE_BASE_ID, year),
            complete=make_complete(**settings),
            today=today.isoformat(),
            memory=memory,
            history=history,
        )
    except Exception:
        log.exception("answer failed")
        give_back(user_counter)  # no answer, so the question doesn't count
        give_back(global_counter)
        return reply(502, {"error": "Something went wrong getting an answer. Try again in a minute."})

    now = datetime.now(timezone.utc)
    conversation_id = conversation_id or new_conversation_id(now)
    sources = [{"number": s.number, "url": s.url} for s in result.sources]
    remembered = result.facts if profile["memory_enabled"] else {}
    saved = True
    try:
        if remembered:
            store.save_memory(user_id, merge_facts(profile["memory"], remembered, now.isoformat()))
        store.save_turn(user_id, conversation_id, question, result.answer, sources, now)
    except Exception:
        # The student still gets the answer; the website says it wasn't saved.
        log.exception("saving the chat failed")
        saved = False

    log.info(json.dumps({
        "question_chars": len(question),
        "history_messages": len(history),
        "facts_saved": len(remembered) if saved else 0,
        "sources": len(result.sources),
        "provider": settings["provider"],
        "model": settings["model_id"],
        "ms": int((time.monotonic() - started) * 1000),
    }))
    return reply(200, {
        "answer": result.answer,
        "sources": sources,
        "conversation_id": conversation_id,
        "remembered": remembered if saved else {},
        "saved": saved,
    })


def count_question(key: str, limit: int, day) -> None:
    try:
        table.update_item(Key={"pk": key}, **counter_update(limit, day))
    except ClientError as err:
        if err.response["Error"]["Code"] != "ConditionalCheckFailedException":
            raise
        if key.startswith("user#"):
            raise LimitReached(f"You've asked {limit} questions today. Come back tomorrow!") from None
        log.warning("global daily limit reached")
        raise LimitReached("WildcatPath is very busy today. Please try again tomorrow.") from None


def give_back(key: str) -> None:
    """Undo one count. Best effort: a failure here must not hide the real error."""
    try:
        table.update_item(Key={"pk": key}, **refund_update())
    except Exception:
        log.warning("could not give back a question count")


def load_settings() -> dict:
    """Model settings from SSM: provider, model_id, base_url, api_key (SecureString)."""
    # "values" check first: in a new Lambda, time.monotonic() can be under 300 s,
    # so the age test alone wrongly says "fresh" before anything was loaded.
    if "values" in _settings and time.monotonic() - _settings["loaded_at"] < SETTINGS_TTL_SECONDS:
        return _settings["values"]
    names = {name: SETTINGS_PREFIX + name for name in ("provider", "model-id", "base-url", "api-key")}
    found = ssm.get_parameters(Names=list(names.values()), WithDecryption=True)["Parameters"]
    by_name = {p["Name"]: p["Value"] for p in found}
    values = {
        "provider": by_name[names["provider"]],
        "model_id": by_name[names["model-id"]],
        "base_url": by_name.get(names["base-url"], ""),
        "api_key": by_name.get(names["api-key"], ""),
    }
    _settings.update(values=values, loaded_at=time.monotonic())
    return values


def reply(status: int, body: dict) -> dict:
    return {
        "statusCode": status,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(body),
    }
