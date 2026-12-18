"""The wildcatpath-users table: memory and saved chats (ADR 0005).

One partition per student, keyed by the Cognito `sub` from the verified token:

    pk = USER#<sub>   sk = PROFILE                           memory, memory_enabled
                      sk = CONV#<conversation id>             title, created_at, updated_at
                      sk = MSG#<conversation id>#<time>#<n>   role, text, sources

Conversation ids start with their creation time, so they sort by date.
Chats expire after CHAT_DAYS without use (TTL on expires_at); memory doesn't.

UserStore takes a boto3 Table, so tests can pass a fake one.
"""

import re
import secrets
from datetime import datetime, timedelta
from decimal import Decimal

CHAT_DAYS = 180
CONVERSATION_ID = re.compile(r"^\d{8}T\d{6}-[0-9a-f]{8}$")
TITLE_CHARS = 80
STUDENT, WILDCATPATH = "student", "wildcatpath"  # message roles


def new_conversation_id(now: datetime) -> str:
    return f"{now:%Y%m%dT%H%M%S}-{secrets.token_hex(4)}"


def is_conversation_id(value) -> bool:
    return isinstance(value, str) and bool(CONVERSATION_ID.match(value))


class UserStore:
    def __init__(self, table):
        self.table = table

    # ---- profile and memory ----

    def profile(self, user: str) -> dict:
        """{"memory": {...}, "memory_enabled": bool}; empty memory, enabled, if none saved."""
        item = self.table.get_item(Key=_key(user, "PROFILE")).get("Item") or {}
        return {
            "memory": _from_dynamo(item.get("memory") or {}),
            "memory_enabled": item.get("memory_enabled", True),
        }

    def save_memory(self, user: str, memory: dict) -> None:
        self.table.update_item(
            Key=_key(user, "PROFILE"),
            UpdateExpression="SET memory = :m",
            ExpressionAttributeValues={":m": _to_dynamo(memory)},
        )

    def set_memory_enabled(self, user: str, enabled: bool) -> None:
        self.table.update_item(
            Key=_key(user, "PROFILE"),
            UpdateExpression="SET memory_enabled = :e",
            ExpressionAttributeValues={":e": enabled},
        )

    def clear_memory(self, user: str) -> None:
        self.save_memory(user, {})

    # ---- conversations ----

    def conversation(self, user: str, conversation_id: str) -> dict | None:
        item = self.table.get_item(Key=_key(user, f"CONV#{conversation_id}")).get("Item")
        return _conversation(item) if item else None

    def conversations(self, user: str) -> list[dict]:
        """Every saved chat, most recently used first."""
        items = [_conversation(i) for i in self._query(user, "CONV#")]
        return sorted(items, key=lambda c: c["updated_at"], reverse=True)

    def messages(self, user: str, conversation_id: str) -> list[dict]:
        """Every message of one chat, oldest first."""
        return [_message(i) for i in self._query(user, f"MSG#{conversation_id}#")]

    def recent_messages(self, user: str, conversation_id: str, count: int) -> list[dict]:
        """The last `count` messages of one chat, oldest first."""
        items = self._query(user, f"MSG#{conversation_id}#", newest_first=True, limit=count)
        return [_message(i) for i in reversed(items)]

    def save_turn(self, user: str, conversation_id: str, question: str, answer: str,
                  sources: list[dict], now: datetime) -> None:
        """The question and its answer; creates the chat (titled by the question) if new."""
        stamp, expires = now.isoformat(), int((now + timedelta(days=CHAT_DAYS)).timestamp())
        existing = self.table.get_item(Key=_key(user, f"CONV#{conversation_id}")).get("Item")
        self.table.put_item(Item={
            **_key(user, f"CONV#{conversation_id}"),
            "title": existing["title"] if existing else _title(question),
            "created_at": existing["created_at"] if existing else stamp,
            "updated_at": stamp,
            "expires_at": expires,
        })
        for n, (role, text, cited) in enumerate([(STUDENT, question, []),
                                                 (WILDCATPATH, answer, sources)]):
            self.table.put_item(Item={
                **_key(user, f"MSG#{conversation_id}#{stamp}#{n}"),
                "role": role,
                "text": text,
                "sources": _to_dynamo(cited),
                "created_at": stamp,
                "expires_at": expires,
            })

    # ---- deleting ----

    def delete_conversation(self, user: str, conversation_id: str) -> None:
        self._delete(self._query(user, f"MSG#{conversation_id}#")
                     + [_key(user, f"CONV#{conversation_id}")])

    def delete_all_conversations(self, user: str) -> None:
        self._delete(self._query(user, "CONV#") + self._query(user, "MSG#"))

    def delete_everything(self, user: str) -> None:
        self._delete(self._query(user, ""))

    # ---- helpers ----

    def _query(self, user: str, prefix: str, newest_first: bool = False,
               limit: int | None = None) -> list[dict]:
        """All items in the student's partition whose sk starts with prefix."""
        args = {
            "KeyConditionExpression": "pk = :pk AND begins_with(sk, :prefix)",
            "ExpressionAttributeValues": {":pk": f"USER#{user}", ":prefix": prefix},
            "ScanIndexForward": not newest_first,
        }
        if limit:
            args["Limit"] = limit
        items: list[dict] = []
        while True:
            page = self.table.query(**args)
            items.extend(page.get("Items", []))
            if limit and len(items) >= limit or "LastEvaluatedKey" not in page:
                return items[:limit] if limit else items
            args["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def _delete(self, items: list[dict]) -> None:
        with self.table.batch_writer() as batch:
            for item in items:
                batch.delete_item(Key={"pk": item["pk"], "sk": item["sk"]})


def _key(user: str, sk: str) -> dict:
    if not user:
        raise ValueError("no user id")  # never write outside a student's own partition
    return {"pk": f"USER#{user}", "sk": sk}


def _title(question: str) -> str:
    question = " ".join(question.split())
    return question if len(question) <= TITLE_CHARS else question[:TITLE_CHARS - 1] + "…"


def _conversation(item: dict) -> dict:
    return {
        "id": item["sk"].removeprefix("CONV#"),
        "title": item["title"],
        "created_at": item["created_at"],
        "updated_at": item["updated_at"],
    }


def _message(item: dict) -> dict:
    return {
        "role": item["role"],
        "text": item["text"],
        "sources": _from_dynamo(item.get("sources") or []),
        "created_at": item["created_at"],
    }


def _to_dynamo(value):
    """DynamoDB rejects Python floats (a GPA of 3.4): store them as Decimal."""
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, dict):
        return {k: _to_dynamo(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_to_dynamo(v) for v in value]
    return value


def _from_dynamo(value):
    """Decimals back to int or float, so the result is plain JSON."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, dict):
        return {k: _from_dynamo(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_from_dynamo(v) for v in value]
    return value
