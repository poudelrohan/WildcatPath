# 0002: DynamoDB for crawl state, one table per purpose

Date: 2026-12-16
Status: accepted

## Context

The crawler has to remember things between runs:
- **Has this page changed?** Skip unchanged pages, so we don't re-clean and re-embed (and pay for) the same text every week.
- **Is this the same file under another name?** Duplicates exist, e.g. `proctoringfaq_.pdf` and `proctoringfaq_1.pdf`.
- **Where did this URL go?** 31 URLs redirect to new addresses.
- **When was it last updated?** So answers can say "updated Oct 2026".
- **What's broken?** 404s and failures, found quickly.

Later phases need storage for users, chat history, degree requirements and student progress. The question is whether to design for those now, and whether everything shares one table.

## Options considered

1. **Only S3 object metadata:** no extra service, but S3 can't answer "which pages share this hash?" or "what changed this week?" without listing and reading every object.
2. **A relational database (Aurora/RDS):** flexible queries, but it costs money while idle and is more to run. Overkill for 200 rows.
3. **DynamoDB, a single table for everything** (the "single-table design" many DynamoDB experts use): the fewest tables and the fastest lookups for related data, but it's hard to learn and read, and it needs every access pattern known up front.
4. **DynamoDB, one table per purpose, each added when its phase needs it:** easy to understand, debug and delete. Costs nothing extra on on-demand billing.

## Decision

We chose **option 4**. Start with one table, **`Pages`**, now. Add `Users`, `Chats`, `Requirements`, `Progress` in Phases 6 and 8, each designed then from its own access patterns.

**`Pages` table: one item per crawled URL**

| Attribute | Type | Example | Purpose |
|---|---|---|---|
| `url` | string, **partition key** | `https://www.cookman.edu/osas/tuition.html` | Final URL after redirects |
| `source` | string | `www` / `catalog` | Where it came from |
| `s3_key` | string | `raw/www/osas/tuition.html` | Link to the raw file |
| `content_hash` | string | `sha256:a3f9…` | Skip unchanged pages, detect duplicates |
| `content_type` | string | `text/html` / `application/pdf` | Decides how to clean it |
| `status` | string | `ok` / `not_found` / `failed` | Find problems |
| `http_status` | number | `200` | Raw detail for debugging |
| `aliases` | string set | old URLs that redirect here | Handle moved pages |
| `first_seen`, `last_fetched`, `last_changed` | ISO timestamp | `2026-12-20T14:03:11Z` | Freshness in answers, change tracking |
| `duplicate_of` | string (optional) | URL of the copy we keep | Index duplicates once |

**Access patterns**

| # | Question | How |
|---|---|---|
| 1 | Get one page's state | `GetItem` by `url` |
| 2 | Is this content already stored under another URL? | Query a **global secondary index** on `content_hash` |
| 3 | What changed in a run / what failed? | `Scan` with a filter. Fine at ~200 items, revisit past ~10,000 |

**Settings:** on-demand billing (pay per request, $0 when idle), AWS-managed encryption, removal policy RETAIN, no point-in-time recovery (the table can be rebuilt by re-crawling).

## Consequences

- Easier: each table is small, readable in the console, and owned by one phase. A beginner can reason about it.
- Easier: no design work for features that don't exist yet. The Phase 6/8 tables get designed when their access patterns are real.
- Harder: if one screen later needs data from several tables at once, it takes a few lookups instead of one query. At this scale that's milliseconds.
- Revisit: if read cost or latency across tables becomes a real problem, consider merging into a single-table design. That would be a good future ADR.
