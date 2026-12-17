"""fetch_page Lambda: download one URL, save it to S3, record it in the Pages table.

Input:  {"url": "https://www.cookman.edu/osas/tuition.html"}
Output: {"url": ..., "result": "new" | "changed" | "unchanged" | "not_found" | "skipped", ...}

Thin on purpose: the rules (scope, S3 names, hashing) live in wildcatpath_core.
Decisions: docs/decisions/0001-s3-layout.md, 0002-dynamodb-crawl-state.md
and 0003-managed-knowledge-base.md (the meta/ sidecar file)
"""

import os
import urllib.error
import urllib.request
from datetime import datetime, timezone

import boto3

from wildcatpath_core.crawl import (
    content_hash,
    has_changed,
    is_in_scope,
    normalize_url,
    raw_key_for,
)
from wildcatpath_core.knowledge import metadata_json, metadata_key_for

BUCKET = os.environ["BUCKET_NAME"]
TABLE_NAME = os.environ["TABLE_NAME"]
USER_AGENT = "WildcatPathBot/0.1 (student project; +https://github.com/poudelrohan/WildcatPath)"
TIMEOUT_SECONDS = 20
MAX_BYTES = 25 * 1024 * 1024  # 25 MB: anything bigger is not a page or form we want

# Created once per Lambda container, then reused across calls (faster).
s3 = boto3.client("s3")
table = boto3.resource("dynamodb").Table(TABLE_NAME)


def handler(event, context):
    requested = normalize_url(event["url"])
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    # 1. Download (urllib follows redirects for us).
    try:
        final_url, content_type, body = download(requested)
    except urllib.error.HTTPError as err:
        if err.code in (404, 410):
            record_missing(requested, err.code, now)
            return {"url": requested, "result": "not_found", "http_status": err.code}
        raise  # 5xx etc.: fail, so Step Functions can retry later

    # 2. Redirected somewhere we don't crawl? Note it and stop.
    if not is_in_scope(final_url):
        return {"url": requested, "result": "skipped", "redirected_to": final_url}
    final_url = normalize_url(final_url)
    aliases = {requested} if final_url != requested else set()

    # 3. Same content as last time? Only bump the "last checked" date.
    new_hash = content_hash(body)
    previous = table.get_item(Key={"url": final_url}).get("Item")
    if previous and not has_changed(previous.get("content_hash"), new_hash):
        mark_unchanged(final_url, aliases, now)
        return {"url": final_url, "result": "unchanged"}

    # 4. New or changed: save the file, then update its row.
    key = raw_key_for(final_url)
    s3.put_object(
        Bucket=BUCKET,
        Key=key,
        Body=body,
        ContentType=content_type,
        Metadata={"source-url": final_url, "fetched-at": now, "sha256": new_hash},
    )
    # The Knowledge Base reads this sidecar file to know the page's real URL (ADR 0003).
    s3.put_object(
        Bucket=BUCKET,
        Key=metadata_key_for(key),
        Body=metadata_json(source_url=final_url, site="www").encode(),
        ContentType="application/json",
    )
    duplicate_of = find_duplicate(new_hash, final_url)
    save_page(final_url, key, new_hash, content_type, aliases, duplicate_of, now)
    return {
        "url": final_url,
        "result": "changed" if previous else "new",
        "s3_key": key,
        "duplicate_of": duplicate_of,
    }


def download(url: str) -> tuple[str, str, bytes]:
    """GET a URL. Returns (final URL after redirects, content type, bytes)."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        body = response.read(MAX_BYTES + 1)
        if len(body) > MAX_BYTES:
            raise ValueError(f"{url} is larger than {MAX_BYTES} bytes")
        content_type = response.headers.get_content_type()  # e.g. "text/html"
        return response.geturl(), content_type, body


def find_duplicate(new_hash: str, url: str) -> str | None:
    """Another URL already stored with these exact bytes? Return it (ADR 0002)."""
    found = table.query(
        IndexName="by-content-hash",
        KeyConditionExpression="content_hash = :h",
        ExpressionAttributeValues={":h": new_hash},
    )["Items"]
    others = sorted(item["url"] for item in found if item["url"] != url)
    return others[0] if others else None


def save_page(url, key, new_hash, content_type, aliases, duplicate_of, now):
    names = {"#s": "status"}  # "status" is a reserved word in DynamoDB
    values = {
        ":src": "www",
        ":key": key,
        ":h": new_hash,
        ":ct": content_type,
        ":ok": "ok",
        ":code": 200,
        ":now": now,
    }
    update = (
        "SET #s = :ok, http_status = :code, #src = :src, s3_key = :key, content_hash = :h, "
        "content_type = :ct, last_fetched = :now, last_changed = :now, "
        "first_seen = if_not_exists(first_seen, :now)"
    )
    names["#src"] = "source"
    if duplicate_of:
        update += ", duplicate_of = :dup"
        values[":dup"] = duplicate_of
    else:
        update += " REMOVE duplicate_of"
    if aliases:
        update += " ADD aliases :a"
        values[":a"] = aliases
    table.update_item(
        Key={"url": url},
        UpdateExpression=update,
        ExpressionAttributeNames=names,
        ExpressionAttributeValues=values,
    )


def mark_unchanged(url, aliases, now):
    update = "SET last_fetched = :now"
    values = {":now": now}
    if aliases:
        update += " ADD aliases :a"
        values[":a"] = aliases
    table.update_item(
        Key={"url": url}, UpdateExpression=update, ExpressionAttributeValues=values
    )


def record_missing(url, code, now):
    table.update_item(
        Key={"url": url},
        UpdateExpression="SET #s = :nf, http_status = :code, last_fetched = :now, "
        "first_seen = if_not_exists(first_seen, :now)",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":nf": "not_found", ":code": code, ":now": now},
    )