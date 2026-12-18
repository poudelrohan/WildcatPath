"""Upload saved catalog pages to S3 and sync the Knowledge Base.

The catalog (catalog.cookman.edu) isn't crawled. Its pages are saved by hand as
Markdown files in inbox/catalog/<year>/ (gitignored), each starting with a line
"Source: https://catalog.cookman.edu/..." This copies them to raw/catalog/<year>/
and writes each one's metadata file (source_url, site=catalog, catalog_year), so
answers link to the real page and can be filtered by the student's catalog year.

Run from the repo root:
    AWS_PROFILE=wildcatpath-dev infra/.venv/bin/python scripts/upload_catalog.py 2025-2027          # dry run
    AWS_PROFILE=wildcatpath-dev infra/.venv/bin/python scripts/upload_catalog.py 2025-2027 --write  # upload
    AWS_PROFILE=wildcatpath-dev infra/.venv/bin/python scripts/upload_catalog.py 2025-2027 --sync   # upload + sync

Safe to run again: it overwrites with the same content. It never deletes; it only
lists files in S3 that are no longer in the folder.
"""

import sys
from pathlib import Path

import boto3

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core"))
from wildcatpath_core.knowledge import (  # noqa: E402
    CATALOG_YEAR,
    catalog_source_url,
    metadata_json,
    metadata_key_for,
)

BUCKET = "wildcatpath-data-309045771753"
KNOWLEDGE_BASE_ID = "TDRFPL3DDC"  # output of the WildcatPath-Knowledge stack
DATA_SOURCE_ID = "WRHTZHB5Q0"


def plan(year: str) -> list[dict]:
    """What to upload: one entry per Markdown file. Raises on any bad file, before uploading anything."""
    folder = ROOT / "inbox" / "catalog" / year
    files = sorted(folder.glob("*.md"))
    if not files:
        raise SystemExit(f"no .md files in {folder}")
    uploads = []
    for path in files:
        text = path.read_text(encoding="utf-8")
        raw_key = f"raw/catalog/{year}/{path.name}"
        uploads.append({
            "path": path,
            "raw_key": raw_key,
            "meta_key": metadata_key_for(raw_key),
            "meta": metadata_json(catalog_source_url(text), "catalog", year),
            "size": len(text.encode()),
        })
    return uploads


def main(year: str, write: bool, sync: bool) -> None:
    if not CATALOG_YEAR.fullmatch(year):
        raise SystemExit(f"catalog year must look like 2025-2027, got {year!r}")
    uploads = plan(year)
    s3 = boto3.client("s3")

    for u in uploads:
        print(f"{'upload' if write else 'would upload'}  {u['raw_key']}  ({u['size']:,} bytes)")
        if write:
            s3.put_object(Bucket=BUCKET, Key=u["raw_key"], Body=u["path"].read_bytes(),
                          ContentType="text/markdown; charset=utf-8")
            s3.put_object(Bucket=BUCKET, Key=u["meta_key"], Body=u["meta"].encode(),
                          ContentType="application/json")

    # Files in S3 that aren't in the folder any more: report only, never delete.
    listed = s3.list_objects_v2(Bucket=BUCKET, Prefix=f"raw/catalog/{year}/").get("Contents", [])
    extra = sorted({o["Key"] for o in listed} - {u["raw_key"] for u in uploads})
    for key in extra:
        print(f"note: {key} is in S3 but not in the folder (left as is)")

    print(f"{'uploaded' if write else 'would upload'} {len(uploads)} pages and their metadata")
    if sync:
        job = boto3.client("bedrock-agent").start_ingestion_job(
            knowledgeBaseId=KNOWLEDGE_BASE_ID, dataSourceId=DATA_SOURCE_ID,
            description=f"catalog {year} upload",
        )["ingestionJob"]
        print(f"sync started: job {job['ingestionJobId']} ({job['status']})")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if len(args) != 1:
        raise SystemExit("usage: upload_catalog.py <catalog year, e.g. 2025-2027> [--write | --sync]")
    sync = "--sync" in sys.argv
    main(args[0], write="--write" in sys.argv or sync, sync=sync)
