# 0001: S3 layout for crawled documents

Date: 2026-12-16
Status: accepted

## Context

The crawler downloads about 200 pages and PDFs from www.cookman.edu ([crawl-scope.md](../crawl-scope.md)). Later, saved catalog pages get added by hand, because the catalog's bot protection blocks automated crawling. Every file then gets cleaned into text, chunked, and indexed for search.

What we need from storage:
- Re-crawling the same page must not create duplicates.
- Improving the cleaning code later must not require downloading everything again.
- When B-CU changes a page, we want the old copy for a while (we already found two different versions of the 2026–27 calendar).
- A `cdk destroy` or a mistake in code must not wipe the data.
- It must stay cheap: a few hundred MB at most.

## Options considered

1. **One folder, everything mixed together:** simplest, but you can't tell raw files from processed ones, and reprocessing gets messy.
2. **Separate buckets per stage (raw bucket, clean bucket):** clear separation, but more infrastructure, more IAM permissions, and more to pay for and manage, with no real benefit at this size.
3. **One bucket, a folder per stage, file names that copy the website's paths:** clear, simple, one set of permissions.

## Decision

We chose **option 3**:

```
wildcatpath-data-<account-id>/
├── raw/                         exact bytes we downloaded or uploaded, never edited
│   ├── www/<path on the site>       e.g. raw/www/osas/tuition.html
│   │                                     raw/www/registrar/_files/Official 2026-2027 Academic Calendar_BCU.pdf
│   └── catalog/<catalog-year>/<name>  e.g. raw/catalog/2024-2025/program-cs-bs.html  (manual uploads, later)
├── clean/                       text version of each raw file, as Markdown
│   └── <same path as raw>.md        e.g. clean/www/osas/tuition.html.md
└── runs/                        one summary per crawl run
    └── <timestamp>.json             e.g. runs/2026-12-20T140000Z.json
```

Rules:
- **Key = site path.** The URL path is decoded, so `%20` becomes a space, and a URL ending in `/` gets `index.html`. The same URL always maps to the same key, so re-crawling overwrites instead of duplicating.
- **Clean key = raw key + `.md`** (`tuition.html` → `tuition.html.md`). Appending instead of replacing the extension avoids collisions, e.g. between `x.html` and `x.pdf`.
- **Each raw object carries metadata:** `source-url`, `fetched-at`, `sha256`.
- **Versioning on.** Old versions (when a page changes) are **deleted automatically after 365 days** by a lifecycle rule. Unfinished uploads are cleaned up after 7 days.
- **Block all public access, enforce HTTPS, S3-managed encryption.**
- **Removal policy RETAIN:** deleting the stack leaves the bucket and its data alone.
- **Vectors live elsewhere:** the search index goes in a separate S3 Vectors bucket (Phase 4). *Update 2026-12-17: replaced by the Managed Knowledge Base's own store, and `meta/` added for its metadata files; `clean/` is now optional. See [ADR 0003](0003-managed-knowledge-base.md).*

## Consequences

- Easier: re-clean everything from `raw/` after a cleaning-code fix. Debug a wrong answer by comparing the raw file with its clean version. The catalog joins later with no design change.
- Easier: one year of page history, so we can see when tuition or a deadline changed.
- Harder: keys with spaces (from B-CU's file names) need correct URL-encoding whenever we build links back to the source. Unit-test that.
- Cost: storage roughly doubles with versions, still well under $0.10/month.
- Revisit if the corpus grows past tens of thousands of files, or if we need per-stage permissions (e.g. a function that may read `raw/` but never write it).
