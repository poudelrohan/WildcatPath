"""chat Lambda: POST /chat behind API Gateway, signed-in users only (ADR 0004).

Request:  {"question": "How much is tuition?", "catalog_year": "2024-2025" (optional)}
Response: {"answer": "...", "sources": [{"number": 1, "url": "https://www.cookman.edu/..."}]}
Errors:   400 bad request, 429 daily limit reached, 502 model failed.

API Gateway has already checked the Google/Cognito token before this runs; the
user's id ("sub") comes from the token's claims.

Privacy: we never log or store the question text, only its length and timings.
Thin on purpose: the chat flow is wildcatpath_core.chat, the limits are
wildcatpath_core.limits.
"""

import json
import logging
import os
import time
from datetime import datetime, timezone

import boto3
from botocore.exceptions import ClientError

from wildcatpath_core.answer import CATALOG_YEAR
from wildcatpath_core.chat import answer_question
from wildcatpath_core.limits import counter_update, global_key, user_key
from wildcatpath_core.providers import kb_search, make_complete

log = logging.getLogger()
log.setLevel(logging.INFO)

KNOWLEDGE_BASE_ID = os.environ["KNOWLEDGE_BASE_ID"]
USAGE_TABLE = os.environ["USAGE_TABLE"]
SETTINGS_PREFIX = os.environ["SETTINGS_PREFIX"]  # e.g. /wildcatpath/chat/
USER_DAILY_LIMIT = int(os.environ["USER_DAILY_LIMIT"])
GLOBAL_DAILY_LIMIT = int(os.environ["GLOBAL_DAILY_LIMIT"])
SETTINGS_TTL_SECONDS = 300  # re-read SSM every 5 min, so a model switch needs no redeploy

table = boto3.resource("dynamodb").Table(USAGE_TABLE)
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
    if not isinstance(question, str) or not question.strip():
        return reply(400, {"error": "Send a question."})
    if year is not None and (not isinstance(year, str) or not CATALOG_YEAR.fullmatch(year)):
        return reply(400, {"error": "catalog_year must look like 2024-2025."})

    today = datetime.now(timezone.utc).date()
    try:
        count_question(user_key(user_id, today), USER_DAILY_LIMIT, today)
        count_question(global_key(today), GLOBAL_DAILY_LIMIT, today)
    except LimitReached as limit:
        return reply(429, {"error": str(limit)})

    settings = load_settings()
    try:
        result = answer_question(
            question,
            search=kb_search(KNOWLEDGE_BASE_ID, year),
            complete=make_complete(**settings),
            today=today.isoformat(),
        )
    except Exception:
        log.exception("answer failed")
        return reply(502, {"error": "Something went wrong getting an answer. Try again in a minute."})

    log.info(json.dumps({
        "question_chars": len(question),
        "sources": len(result.sources),
        "provider": settings["provider"],
        "model": settings["model_id"],
        "ms": int((time.monotonic() - started) * 1000),
    }))
    return reply(200, {
        "answer": result.answer,
        "sources": [{"number": s.number, "url": s.url} for s in result.sources],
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
