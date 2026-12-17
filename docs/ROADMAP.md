# WildcatPath roadmap (AWS edition)

We build this one phase at a time, AWS-first: wherever a managed AWS service fits, we use it, so the project teaches cloud engineering as well as RAG. Each phase has a goal, what you'll learn, which AWS services it introduces, and a "done when" checklist. Don't start a phase until the previous one is done.

Tick boxes as you go (`- [x]`). This file is the source of truth for "where are we?".

**Rule for every phase:** all AWS resources are created with **AWS CDK (Python)**, never by clicking in the console. Clicking around in the console to *explore* is fine; creating things that way isn't. That's what makes this project reproducible and impressive.

---

## Phase 0: Planning ← mostly done

- [x] Pick a name (WildcatPath)
- [x] Create the project folder and docs
- [x] First-pass cost estimate ([COST.md](COST.md))
- [x] Decide to build AWS-first (2026-12-16)
- [ ] Read this roadmap and COST.md; change anything you disagree with
- [ ] `git init`, first commit, push to a new GitHub repo

---

## Phase 0.5: AWS account setup (do this before ANY other AWS work)

**Goal:** a safe AWS account that can't surprise you with a bill. Step-by-step: [aws-setup.md](aws-setup.md).

**You'll learn:** IAM, account security, billing controls.
**AWS services:** IAM, AWS Budgets, CloudTrail, AWS CLI, CDK.

- [x] Create the AWS account.
- [x] Turn on **MFA for the root user**, then stop using root.
- [x] Create a **budget** of $10/month with email alerts at 50%, 80%, and 100%. Also enable a **Cost Anomaly Detection** monitor.
- [ ] Do the five **Free Tier credit activities** ($20 each) and clean up after each.
- [ ] Create an **IAM admin user** with MFA (no access keys), and sign in to the CLI with `aws login`. *(User + `aws login` done; MFA on `rohan-admin` still missing.)* On the Free plan, don't enable IAM Identity Center or Organizations: it auto-upgrades the account and expires the credits.
- [x] Pick one region and stick to it (suggestion: `us-east-1`, which gets new services first).
- [x] Install the AWS CLI and CDK; run `cdk bootstrap`.
- [ ] Check in the **Bedrock console** which Claude models and embedding models your region offers, and request access to them.
- [x] Deploy a "hello world" CDK stack (one S3 bucket), then **destroy it** with `cdk destroy`. You've just learned the whole infrastructure-as-code loop.

**Done when:** you can deploy and destroy a stack from your terminal, and the budget alert email is confirmed.

---

## Phase 1: Data audit

**Goal:** know exactly where B-CU's information lives and what shape it's in. (Started: see [data-audit.md](data-audit.md).)

**You'll learn:** requirements gathering, scraping ethics.

- [x] Check `robots.txt` (done: see data-audit.md). Still to do: read the site's terms of use
- [ ] Finish the "Still to check" list in data-audit.md
- [x] Pick the MVP programs: **Computer Science, B.S.** (2024–25 + 2025–27 catalogs)
- [x] Write 20–30 real student questions with source URLs: 33 in data-audit.md (a few answers still TBD)

**Done when:** every question points to the exact page that answers it.

---

## Phase 2: Design

**Goal:** decide how the AWS system fits together, and write it down before coding.

**You'll learn:** cloud architecture, NoSQL data modeling, writing ADRs.

- [ ] Finalize the diagram in [architecture.md](architecture.md)
- [ ] Design the **DynamoDB** tables from your access patterns (list the queries first, then the keys)
- [ ] Design the **S3 layout** (`raw/`, `clean/`, `pdf/`, with catalog year and date in the keys)
- [ ] Write ADRs for: LLM per task, crawler design. *(Vector store, embedding model and chunking: decided by the Managed Knowledge Base, [ADR 0003](decisions/0003-managed-knowledge-base.md).)*
- [ ] Define the MVP scope: what's in v1, and what's explicitly out

**Done when:** someone else could read architecture.md and understand how the pieces fit.

---

## Phase 3: Crawler and raw storage

**Goal:** B-CU pages land in S3 automatically, politely, and without duplicates.

**You'll learn:** serverless functions, workflow orchestration, retries, idempotency.
**AWS services:** S3, Lambda, Step Functions, EventBridge Scheduler, CloudWatch Logs.

- [x] CDK stack: an S3 bucket with versioning, encryption, and **Block Public Access** on
- [x] Lambda `fetch_page`: downloads one URL and saves the raw HTML or PDF to S3 with metadata (URL, fetch time, content hash)
- [x] Step Functions workflow: read the URL list → a **Map state with concurrency 1** → `fetch_page` → a **Wait state of 1 second** (the catalog isn't crawled, so its 120 s crawl-delay doesn't apply)
- [x] Skip unchanged pages: compare the content hash with the last saved version
- [x] Retries with backoff on failures, plus a **failure path** for URLs that keep failing (marked `failed` in the run summary)
- [x] Run it on the 202 seed URLs, then check the S3 objects by hand (2026-12-16: 201 new, 1 unchanged, 1 duplicate; second run 202 unchanged)
- [ ] **EventBridge Scheduler** starts the crawl weekly
- [ ] Optional: follow links one step deep from the seed pages ([crawl-scope.md](crawl-scope.md))

**Done when:** one Step Functions run fills S3 with your MVP pages, and a second run downloads nothing new.

---

## Phase 4: Indexing with a Managed Knowledge Base

**Goal:** make the crawled pages searchable, with Bedrock doing the parsing, chunking, embedding and storage ([ADR 0003](decisions/0003-managed-knowledge-base.md)).

**You'll learn:** managed RAG services, metadata filtering, IAM for AWS services, keeping an index in sync.
**AWS services:** Bedrock Knowledge Bases (managed), S3, Step Functions.

- [x] Before building: confirm prices and region ($5/GB-month, $0.001 per `Retrieve`, `us-east-1` supported; see ADR 0003 "Checks")
- [ ] Submit the Anthropic use-case form in the Bedrock console so the account can call Claude Haiku 5.5 (needed by Phase 5)
- [x] One-file test: metadata files go at `meta/<full S3 key>.metadata.json`, and `Retrieve` returns `source_url` (2026-12-17)
- [x] Metadata files: `fetch_page` writes `meta/<raw key>.metadata.json` (e.g. `meta/raw/www/osas/tuition.html.metadata.json`) with `source_url` and `site`. A small helper in `wildcatpath_core` builds the key and the JSON, with unit tests.
- [x] Backfill metadata files for the 202 pages already in `raw/www/` (`scripts/backfill_metadata.py`)
- [x] CDK stack `WildcatPath-Knowledge`: an IAM role that can only read `raw/` and `meta/`, a Knowledge Base with `type: MANAGED`, and an S3 data source limited to `raw/www/` and `raw/catalog/`
- [x] First sync (ingestion job); check it reports no failed files (2026-12-17: 202 scanned, 202 indexed, 0 failed)
- [x] `Retrieve` test on www pages: tuition, financial aid, drop deadline, library, ID card and the CS program all return the right page with its cookman.edu URL; the `site` filter works (2026-12-17)
- [ ] `Retrieve` test: "computer science credit hours" returns the right catalog page (waits for the catalog pages in `raw/catalog/`)
- [ ] Quality check: run `Retrieve` on ~10 audit questions. If menus or footers crowd the results, add a cleaning step that writes Markdown to `clean/` and point the Knowledge Base there instead
- [ ] Crawl workflow: last step starts a Knowledge Base sync, so the weekly crawl keeps the index fresh

**Done when:** a `Retrieve` call for "computer science credit hours" returns the right chunk with its source URL, and a re-crawl + sync updates only changed pages.

---

## Phase 5: Prototype the RAG answer

**Goal:** ask a question, get a cited answer. Prove the core works before building an API around it.

**You'll learn:** how RAG actually works, prompting, LLM calls through Bedrock.
**AWS services:** Bedrock (Claude, Converse API), Bedrock Knowledge Bases (`Retrieve`).

- [ ] Local Python script: `Retrieve` the top chunks from the Knowledge Base (filtered by catalog year when it matters) → send them to Claude on Bedrock with the Converse API → print the answer with source URLs
- [ ] Prompt rules: answer only from the given sources, always cite, say "I don't know" otherwise
- [ ] Run 10 of your audit questions; write down which fail and why

**Done when:** most questions about one program get correct, cited answers.

---

## Phase 6: API and auth

**Goal:** a secure, deployed chat API.

**You'll learn:** serverless APIs, authentication with JWTs, least-privilege IAM.
**AWS services:** API Gateway (HTTP API) or a Lambda function URL with response streaming, Cognito, DynamoDB, Secrets Manager.

- [ ] **Cognito** user pool for sign-up and sign-in
- [ ] `/chat` endpoint: Lambda behind API Gateway with a Cognito authorizer. Use a function URL instead if you want streamed answers.
- [ ] **DynamoDB** tables for users, chat history, and progress (on-demand billing)
- [ ] Every Lambda gets its own IAM role with **only** the permissions it needs. Review them.
- [ ] Rate limiting: API Gateway throttling plus a per-user daily question count in DynamoDB. A must, not a nice-to-have: every Knowledge Base search costs money
- [ ] Integration tests against the deployed dev stack

**Done when:** a signed-in user can chat via curl, and an unsigned request is rejected.

---

## Phase 7: Frontend

**Goal:** a web app students can actually use.

**You'll learn:** full-stack development, hosting on a CDN, streaming UIs.
**AWS services:** Amplify Hosting (or S3 + CloudFront), Cognito.

- [ ] Next.js (or React) app with a chat page showing streamed answers and source links
- [ ] Sign-in through Cognito (the Amplify UI library makes this easy)
- [ ] Chat history page
- [ ] Deploy on Amplify Hosting, connected to GitHub

**Done when:** a friend can sign up and chat from their phone.

---

## Phase 8: Degree journey (the main feature)

**Goal:** structured requirements and a progress dashboard.

**You'll learn:** LLM structured output, batch processing, data validation.
**AWS services:** Bedrock (batch inference for cheap bulk extraction), DynamoDB.

- [ ] Extract each MVP program's requirements into structured JSON with Claude (course or gen ed slot, credits, year, semester, minimum grade). Hand-check every program.
- [ ] Store programs, courses, and requirements in DynamoDB
- [ ] Profile: student picks major, minor, and catalog year
- [ ] Mark courses as done, in progress, or planned
- [ ] Dashboard: progress bar, remaining requirements, prerequisites
- [ ] Give the chatbot tools (`get_requirements`, `get_my_progress`) so it can answer "what should I take next?"

**Done when:** the dashboard matches your real degree audit for your own major.

---

## Phase 9: Ship it properly (DevOps)

**Goal:** automated deploys, monitoring, and a scheduled re-crawl.

**You'll learn:** CI/CD, keyless cloud auth, observability, multiple environments.
**AWS services:** CloudWatch (dashboards, alarms), EventBridge Scheduler, IAM OIDC provider.

- [ ] GitHub Actions: lint, test, `cdk synth` on every PR; `cdk deploy` on merge to `main`
- [ ] GitHub → AWS through **OIDC** (no AWS keys stored in GitHub)
- [ ] Separate `dev` and `prod` stacks
- [ ] Weekly crawl + Knowledge Base sync runs on its own; only changed pages get re-indexed
- [ ] CloudWatch dashboard: requests, errors, latency, tokens, and cost per day
- [ ] Alarms: Lambda errors, failed crawler runs, daily spend

**Done when:** merging a PR deploys automatically and the weekly crawl runs without you.

---

## Phase 10: Measure and compare

**Goal:** numbers for your resume, plus a managed-vs-custom comparison.

**You'll learn:** evaluation, experiment design.
**AWS services:** Bedrock Knowledge Bases (customer-managed, for comparison), S3 Vectors.

- [ ] Turn your Phase 1 questions into an eval set and measure retrieval hit rate and answer accuracy
- [ ] Try one change at a time (metadata filters, number of results, cleaned vs. raw pages, model, prompt) and record results
- [ ] **Experiment:** build a **customer-managed Knowledge Base on S3 Vectors** over the same S3 data, where you choose the chunking (fixed, hierarchical, semantic). Run the same eval and compare accuracy, cost per question, and effort against the managed one. Then tear it down.
- [ ] Measure p50/p95 latency and cost per question

**Done when:** you have a results table you can explain in an interview.

---

## Phase 11: Launch and feedback

- [ ] Thumbs up/down on every answer, saved to DynamoDB
- [ ] Let 5–10 classmates use it; collect what breaks
- [ ] Final README: architecture diagram, AWS services used and why, results, screenshots
- [ ] Resume bullets from your real numbers
- [ ] Optional: take the AWS Certified Cloud Practitioner or Solutions Architect – Associate exam
