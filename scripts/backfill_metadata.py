"""One-time: write the Knowledge Base metadata file for every page already crawled.

fetch_page writes meta/<raw key>.metadata.json for new or changed pages, but the
pages saved before that change have none. This reads the Pages table and writes
the missing files. Safe to run again: it only overwrites with the same content.

Run from the repo root:
    AWS_PROFILE=wildcatpath-dev infra/.venv/bin/python scripts/backfill_metadata.py           # dry run
    AWS_PROFILE=wildcatpath-dev infra/.venv/bin/python scripts/backfill_metadata.py --write
"""

import sys
from pathlib import Path

import boto3

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
from wildcatpath_core.knowledge import metadata_json, metadata_key_for  # noqa: E402

BUCKET = "wildcatpath-data-309045771753"
TABLE = "wildcatpath-pages"


def main(write: bool) -> None:
    s3 = boto3.client("s3")
    table = boto3.resource("dynamodb").Table(TABLE)

    rows, kwargs = [], {}
    while True:
        page = table.scan(**kwargs)
        rows += page["Items"]
        if "LastEvaluatedKey" not in page:
            break
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    pages = [r for r in rows if r.get("status") == "ok" and r.get("s3_key")]
    print(f"{len(rows)} rows, {len(pages)} saved pages")
    for row in sorted(pages, key=lambda r: r["s3_key"]):
        key = metadata_key_for(row["s3_key"])
        body = metadata_json(source_url=row["url"], site=row.get("source", "www"))
        if write:
            s3.put_object(Bucket=BUCKET, Key=key, Body=body.encode(), ContentType="application/json")
    print(("wrote" if write else "would write"), len(pages), "metadata files")


if __name__ == "__main__":
    main(write="--write" in sys.argv)
