"""Turn Knowledge Base search results into numbered sources for the model.

The chat flow (ADR 0003): Retrieve the top chunks, number them by page, send them
to the model with the question, and show the numbered links under the answer.
The model cites "[1]", "[2]"..., and each number points to one cookman.edu URL.

Pure functions only: no network, no AWS. The prompt itself lives in prompts.py.
"""

import re
from dataclasses import dataclass, field

CATALOG_YEAR = re.compile(r"\d{4}-\d{4}")


@dataclass
class Source:
    """One page the answer may cite, with the chunks we found on it."""

    number: int
    url: str
    chunks: list[str] = field(default_factory=list)
    best_score: float = 0.0


def sources_from_results(results: list[dict]) -> list[Source]:
    """Group Retrieve results by page URL, keeping the search order.

    Several chunks often come from the same page; they share one number so the
    student sees each link once. Results without a source_url (should not happen
    after the metadata backfill) fall back to the S3 address.
    """
    by_url: dict[str, Source] = {}
    for result in results:
        metadata = result.get("metadata", {})
        url = metadata.get("source_url") or metadata.get("_source_uri") or "unknown"
        text = result.get("content", {}).get("text", "").strip()
        score = result.get("score", 0.0)
        if url not in by_url:
            by_url[url] = Source(number=len(by_url) + 1, url=url)
        source = by_url[url]
        if text:
            source.chunks.append(text)
        source.best_score = max(source.best_score, score)
    return list(by_url.values())


def merge_results(*result_lists: list[dict], limit: int) -> list[dict]:
    """Combine Retrieve results from several queries by taking turns, dropping repeats.

    Turns, not one big sort by score: scores from different queries aren't on the
    same scale, and a pure sort let the keyword search push out the page that
    actually answered the question. Taking turns keeps each query's best chunks.
    Repeats are found by chunk id when Bedrock gives one, else by the text itself.
    """
    merged: list[dict] = []
    seen: set[str] = set()
    longest = max((len(results) for results in result_lists), default=0)
    for rank in range(longest):
        for results in result_lists:
            if rank >= len(results) or len(merged) >= limit:
                continue
            result = results[rank]
            key = result.get("metadata", {}).get("_chunk_id") or result.get("content", {}).get("text", "")
            if key not in seen:
                seen.add(key)
                merged.append(result)
    return merged


def context_block(sources: list[Source]) -> str:
    """The text the model reads: each source's number, URL and chunks."""
    parts = []
    for source in sources:
        body = "\n...\n".join(source.chunks)
        parts.append(f"[{source.number}] {source.url}\n{body}")
    return "\n\n".join(parts)


def source_list(sources: list[Source]) -> str:
    """The links shown under the answer, e.g. "[1] https://www.cookman.edu/..."."""
    return "\n".join(f"[{s.number}] {s.url}" for s in sources)


def search_filter(catalog_year: str | None = None) -> dict | None:
    """Retrieve filter: with a year, only that catalog plus the www pages.

    www pages have no catalog_year, so a plain equals filter would drop them;
    orAll keeps both. Managed KB filters only match exact values (ADR 0003).
    """
    if catalog_year is None:
        return None
    if not CATALOG_YEAR.fullmatch(catalog_year):
        raise ValueError(f"catalog year must look like 2024-2025, got {catalog_year!r}")
    return {
        "orAll": [
            {"equals": {"key": "catalog_year", "value": catalog_year}},
            {"equals": {"key": "site", "value": "www"}},
        ]
    }
