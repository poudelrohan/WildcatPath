"""Metadata files for the Bedrock Knowledge Base.

Each page in raw/ gets a small JSON file under meta/ that tells the Knowledge Base
where the page really lives (its cookman.edu URL) and what it is. The Knowledge
Base returns these fields with every search result, and can filter on them.

Pure functions only: no network, no AWS. Decision: docs/decisions/0003-managed-knowledge-base.md
(layout tested 2026-12-17: meta/ + the page's full S3 key + .metadata.json).
"""

import json
import re

METADATA_PREFIX = "meta/"
SITES = ("www", "catalog")
MAX_METADATA_BYTES = 10 * 1024  # Bedrock's limit for one metadata file

# Catalog years as B-CU writes them: "2024-2025", "2025-2027".
CATALOG_YEAR = re.compile(r"\d{4}-\d{4}")


def metadata_key_for(raw_key: str) -> str:
    """S3 key for a page's metadata file: meta/ + the raw key + .metadata.json.

    raw/www/osas/tuition.html -> meta/raw/www/osas/tuition.html.metadata.json
    """
    if not raw_key.startswith("raw/"):
        raise ValueError(f"not a raw key: {raw_key!r}")
    return f"{METADATA_PREFIX}{raw_key}.metadata.json"


def _string(value: str) -> dict:
    """One attribute in the shape Bedrock expects."""
    return {"value": {"type": "STRING", "stringValue": value}}


def metadata_json(source_url: str, site: str, catalog_year: str | None = None) -> str:
    """The metadata file's contents, as JSON text.

    - source_url: the real page address, so answers can link to it
    - site: "www" (crawled) or "catalog" (saved by hand)
    - catalog_year: required for catalog pages, e.g. "2024-2025"; not allowed for www.
      Managed Knowledge Base filters match whole values only, so the format must
      be exact.
    """
    if site not in SITES:
        raise ValueError(f"site must be one of {SITES}, got {site!r}")
    if site == "catalog" and catalog_year is None:
        raise ValueError("catalog pages need a catalog_year")
    if site == "www" and catalog_year is not None:
        raise ValueError("www pages don't have a catalog_year")
    if catalog_year is not None and not CATALOG_YEAR.fullmatch(catalog_year):
        raise ValueError(f"catalog_year must look like 2024-2025, got {catalog_year!r}")

    attributes = {"source_url": _string(source_url), "site": _string(site)}
    if catalog_year is not None:
        attributes["catalog_year"] = _string(catalog_year)

    text = json.dumps({"metadataAttributes": attributes}, indent=2)
    if len(text.encode()) > MAX_METADATA_BYTES:
        raise ValueError(f"metadata is over Bedrock's {MAX_METADATA_BYTES} byte limit")
    return text


# Catalog pages saved by hand are Markdown files whose first line names the page:
#   Source: https://catalog.cookman.edu/preview_program.php?catoid=51&poid=5017
CATALOG_SOURCE = re.compile(r"Source: (https://catalog\.cookman\.edu/\S+)")


def catalog_source_url(text: str) -> str:
    """The catalog page a saved Markdown file came from, read from its first line."""
    first_line = text.split("\n", 1)[0].strip()
    match = CATALOG_SOURCE.fullmatch(first_line)
    if not match:
        raise ValueError(f"first line must be 'Source: https://catalog.cookman.edu/...', got {first_line[:80]!r}")
    return match.group(1)
