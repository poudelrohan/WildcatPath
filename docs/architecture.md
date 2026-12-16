# Architecture (AWS edition)

> **Draft.** This is the starting design. It gets finalized in Phase 2, and each real choice is recorded as an ADR in [decisions/](decisions/).

## Principles

1. **Serverless first:** nothing runs (or bills) when nobody is using it.
2. **Everything in code:** all infrastructure is AWS CDK (Python). No resources created by clicking.
3. **Least privilege:** every Lambda has its own IAM role with only the permissions it needs.
4. **Polite crawling:** one request at a time, 120 seconds apart on the catalog (its robots.txt asks for this).
5. **Idempotent pipeline:** re-running any step doesn't create duplicates; unchanged pages are skipped.

## Diagram

```
 ┌──────────────────────── INGESTION (weekly, automated) ─────────────────────────┐
 │                                                                                 │
 │  EventBridge Scheduler (weekly)                                                 │
 │        │                                                                        │
 │        ▼                                                                        │
 │  Step Functions: crawler workflow                                               │
 │   ├─ load URL list (catalog programs + filtered sitemap pages)                  │
 │   └─ Map (concurrency 1):  Lambda fetch_page ──► Wait 120s ──► next URL         │
 │                                  │                                              │
 │                                  ▼                                              │
 │                     S3  raw/{source}/{catalog_year}/{page}.html|.pdf            │
 │                                  │  (only if the content hash changed)          │
 │                                  ▼                                              │
 │                     S3 event ──► SQS queue ──► Lambda process_document          │
 │                                                 ├─ HTML → clean Markdown        │
 │                                                 ├─ PDF  → Textract → text       │
 │                                                 └─ save to S3 clean/            │
 │                                                        │                        │
 │                                                        ▼                        │
 │                                  Lambda chunk_and_embed                         │
 │                                   ├─ split by headings, attach metadata         │
 │                                   ├─ Bedrock embedding model                    │
 │                                   └─ write vectors ──► S3 Vectors index         │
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
 │   ├─ embed question (Bedrock) ──► query S3 Vectors (filter: program, year)      │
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
| Crawler orchestration | Step Functions (Standard) | Map state, concurrency 1, Wait 120s, retries, failure path |
| Scheduling | EventBridge Scheduler | Weekly re-crawl |
| Processing queue | SQS (+ dead-letter queue) | Absorbs bursts, retries failed documents |
| Compute | Lambda (Python) | One function per job |
| PDF text | Textract | Only for PDFs (calendars, handbook) |
| Embeddings | Bedrock | Model chosen in Phase 2 (ADR) |
| Vector store | S3 Vectors | Alternative: Aurora PostgreSQL + pgvector (ADR) |
| App data | DynamoDB (on-demand) | Users, progress, chats, programs, requirements |
| LLM | Claude on Bedrock | Haiku 5.5 to start; switch to Sonnet 5.5 only if evals justify it |
| API | API Gateway HTTP API or Lambda function URL | Function URL if streaming matters |
| Auth | Cognito user pool | JWTs checked by the API |
| Frontend hosting | Amplify Hosting | Connected to GitHub |
| Infrastructure as code | AWS CDK (Python) | Separate stacks: storage, ingestion, api, web |
| CI/CD | GitHub Actions + OIDC | No stored AWS keys |
| Monitoring | CloudWatch | Dashboard + alarms |

## S3 layout (draft)

```
s3://wildcatpath-docs-<account>/
  raw/catalog/2025-2027-ug/program-5017.html
  raw/catalog/2025-2027-ug/course-58172.html
  raw/site/osas/tuition.html
  raw/site/registrar/official-2026-2027-academic-calendar.pdf
  clean/...            (same keys, .md)
  manifests/crawl-2026-12-20.json   (what was fetched, hashes, failures)
```

## DynamoDB access patterns (start here in Phase 2)

Design DynamoDB from the queries you need, not from entities. Draft list:

1. Get a user's profile (major, minor, catalog year)
2. Get all courses a user has completed or planned
3. Get all requirements for a program in a catalog year
4. Get one course's details and prerequisites
5. Get a user's recent chat messages
6. Count a user's questions today (rate limit)

## To decide in Phase 2 (ADRs)

- [ ] Vector store: S3 Vectors vs. Aurora pgvector
- [ ] Embedding model
- [ ] Chunking strategy
- [ ] DynamoDB design: single table vs. several tables
- [ ] API: API Gateway vs. Lambda function URL (streaming)
- [ ] How the crawler gets its URL list (catalog program index + filtered sitemap)
- [ ] MVP scope
