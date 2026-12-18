"""Daily question limits (ADR 0004): per user, and for everyone together.

Every question costs money (two Knowledge Base searches plus model calls), and
any Google account can sign in, so the chat Lambda counts questions per day in
the DynamoDB table wildcatpath-usage before answering.

One item per counter, keyed by day in UTC:
    pk = "user#<cognito sub>#2026-12-17"   this user's questions today
    pk = "all#2026-12-17"                  everyone's questions today (cost brake)
Each item has expires_at (TTL), so DynamoDB deletes old counters by itself.

Pure functions only: the handler does the DynamoDB call with these values.
"""

from datetime import date, datetime, time, timedelta, timezone

KEEP_COUNTERS_DAYS = 2  # a little after midnight UTC, the counter is no longer needed


def user_key(user_id: str, day: date) -> str:
    if not user_id or "#" in user_id:
        raise ValueError(f"bad user id: {user_id!r}")
    return f"user#{user_id}#{day.isoformat()}"


def global_key(day: date) -> str:
    return f"all#{day.isoformat()}"


def expires_at(day: date) -> int:
    """Unix time when DynamoDB may delete this day's counters."""
    end = datetime.combine(day, time.min, tzinfo=timezone.utc) + timedelta(days=KEEP_COUNTERS_DAYS)
    return int(end.timestamp())


def counter_update(limit: int, day: date) -> dict:
    """UpdateItem arguments: add 1 only while the count is below the limit.

    The condition makes the check and the +1 a single step, so two questions
    arriving at the same moment can't both slip past the limit.
    """
    if limit < 1:
        raise ValueError("limit must be at least 1")
    return {
        "UpdateExpression": "ADD question_count :one SET expires_at = :exp",
        "ConditionExpression": "attribute_not_exists(question_count) OR question_count < :limit",
        "ExpressionAttributeValues": {":one": 1, ":limit": limit, ":exp": expires_at(day)},
        "ReturnValues": "UPDATED_NEW",
    }


def refund_update() -> dict:
    """UpdateItem arguments: take back 1, for a question that got no answer.

    The condition keeps the count from going below zero (for example if the
    counter expired in between).
    """
    return {
        "UpdateExpression": "ADD question_count :minus",
        "ConditionExpression": "question_count > :zero",
        "ExpressionAttributeValues": {":minus": -1, ":zero": 0},
    }
