# Architecture (AWS edition)

> **Draft.** This is the starting design. It gets finalized in Phase 2, and each real choice is recorded as an ADR in [decisions/](decisions/).

## Principles

1. **Serverless first:** nothing runs (or bills) when nobody is using it.
2. **Everything in code:** all infrastructure is AWS CDK (Python). No resources created by clicking.
3. **Least privilege:** every Lambda has its own IAM role with only the permissions it needs.
4. **Polite crawling, no evasion:** one request at a time, about 1 second apart on www.cookman.edu. The catalog is behind AWS WAF bot control, so it's **not crawled**: its pages are saved by hand and uploaded (see [data-audit.md](data-audit.md)).
5. **Idempotent pipeline:** re-running any step doesn't create duplicates; unchanged pages are skipped.

## Diagram

```
 ┌──────────────────────── INGESTION (weekly, automated) ─────────────────────────┐
 │                                                                                 │
 │  EventBridge Scheduler (weekly)                                                 │
 │        │                                                                        │
 │        ▼                                                                        │
 │  Step Functions: crawler workflow                                               │
 │   ├─ load URL list (config/www-seed-urls.txt + links 1 step deep)              │
 │   └─ Map (concurrency 1):  Lambda fetch_page ──► Wait ~1s ──► next URL          │
 │                                  │                                              │
 │                                  ▼                                              │
 │        S3 raw/www/<site path>  +  DynamoDB Pages (hash, status, dates)          │
 │        + S3 meta/<path>.metadata.json (source URL, site)                        │
 │                                  ▼                                              │
 │                    Step Functions last step: start Knowledge Base sync          │
 │                                  │  (re-indexes only changed files)             │
 │                                  ▼                                              │
 │            Bedrock Managed Knowledge Base  (ADR 0003)                           │
 │             ├─ S3 data source: raw/www/ + raw/catalog/                          │
 │             ├─ managed parsing (HTML + PDF), chunking, embeddings               │
 │             └─ managed vector store (hidden, nothing to run)                    │
 │                                                                                 │
 │  (Phase 8) Bedrock batch inference: program pages ──► structured requirements   │
 │                                                       ──► DynamoDB              │
 └─────────────────────────────────────────────────────────────────────────────────┘

 ┌──────────────────────────── SERVING (per request) ─────────────────────────────┐
 │                                                                                 │
 │  Browser ──► Amplify Hosting (Next.js)                                          │
 │     │            sign-in via Cognito                                            │
 │     ▼                                                                           │
 │  API Gateway (Cognito authorizer)  or  Lambda function URL (streaming)          │
 │     │                                                                           │
 │     ▼                                                                           │
 │  Lambda chat                                                                    │
 │   ├─ load profile + progress ◄── DynamoDB                                       │
 │   ├─ Retrieve from the Knowledge Base (filter: catalog year)                    │
 │   ├─ Claude on Bedrock, with tools: get_requirements, get_my_progress           │
 │   ├─ save chat turn ──► DynamoDB                                                │
 │   └─ stream answer + source URLs back                                           │
 │                                                                                 │
 │  Cross-cutting: CloudWatch (logs, metrics, alarms) · SSM Parameter Store ·      │
 │                 IAM roles per function · AWS Budgets                            │
 └─────────────────────────────────────────────────────────────────────────────────┘
```

## Components

| Component | AWS service | Notes |
|---|---|---|
| Document storage | S3 | Versioning on, Block Public Access on, encrypted |
| Crawler orchestration | Step Functions (Standard) | Map state, concurrency 1, short Wait, retries, failure path |
| Crawl state | DynamoDB `Pages` | One item per URL: hash, status, redirects, dates ([ADR 0002](decisions/0002-dynamodb-crawl-state.md)) |
| Catalog pages | Manual upload to S3 | Saved from a browser into `raw/catalog/<year>/` |
| Scheduling | EventBridge Scheduler | Weekly re-crawl |
| Compute | Lambda (Python) | One function per job |
| Parsing, chunking, embeddings, vector store | Bedrock Managed Knowledge Base | All managed; S3 data source; metadata files for filters and source links ([ADR 0003](decisions/0003-managed-knowledge-base.md)) |
| Search | Knowledge Base `Retrieve` API | About $1 per 1,000 calls, so the chat API rate-limits per user |
| App data | DynamoDB (on-demand) | One table per purpose, added per phase: Users, Chats (Phase 6), Requirements, Progress (Phase 8) |
| LLM | Claude on Bedrock (Converse API) | Haiku 5.5 (`us.anthropic.claude-haiku-5-5`) to start; switch to Sonnet 5.5 only if evals justify it. **Not tied to one model:** the model ID is a string in SSM (`/wildcatpath/chat-model-id`), read by the chat Lambda, so a swap needs no code change or deploy. IAM allows only an approved list of models. Run the eval set before any switch |
| API | API Gateway HTTP API or Lambda function URL | Function URL if streaming matters |
| Auth | Cognito user pool | JWTs checked by the API |
| Frontend hosting | Amplify Hosting | Connected to GitHub |
| Infrastructure as code | AWS CDK (Python) | Separate stacks: storage, ingestion, api, web |
| CI/CD | GitHub Actions + OIDC | No stored AWS keys |
| Monitoring | CloudWatch | Dashboard + alarms |

## S3 layout (decided: [ADR 0001](decisions/0001-s3-layout.md))

```
s3://wildcatpath-data-<account-id>/
  raw/www/osas/tuition.html                      exact download, never edited
  raw/www/registrar/_files/Official 2026-2027 Academic Calendar_BCU.pdf
  raw/catalog/2024-2025/program-cs-bs.html       manual upload (later)
  meta/www/osas/tuition.html.metadata.json       source URL + site, read by the Knowledge Base
  clean/www/osas/tuition.html.md                 only if we add a cleaning step (ADR 0003)
  runs/2026-12-20T140000Z.json                   one summary per crawl
```

Versioning on, old versions deleted after 365 days, public access blocked, HTTPS only, RETAIN on stack delete.

## DynamoDB

**Now:** `Pages`, one item per crawled URL, partition key `url`, with a GSI on `content_hash` for duplicate detection. Full schema in [ADR 0002](decisions/0002-dynamodb-crawl-state.md).

**Later** (each designed in its own phase from these access patterns):

1. Get a user's profile (major, minor, catalog year)
2. Get all courses a user has completed or planned
3. Get all requirements for a program in a catalog year
4. Get one course's details and prerequisites
5. Get a user's recent chat messages
6. Count a user's questions today (rate limit)

## To decide in Phase 2 (ADRs)

- [x] Vector store, embedding model, chunking: Bedrock Managed Knowledge Base handles all three ([ADR 0003](decisions/0003-managed-knowledge-base.md))
- [x] DynamoDB design: several tables, one per purpose ([ADR 0002](decisions/0002-dynamodb-crawl-state.md))
- [ ] API: API Gateway vs. Lambda function URL (streaming)
- [x] How the crawler gets its URL list: checked seed list + links 1 step deep ([crawl-scope.md](crawl-scope.md))
- [x] S3 layout ([ADR 0001](decisions/0001-s3-layout.md))
- [ ] MVP scope
