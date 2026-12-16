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
- [ ] Write ADRs for: vector store (S3 Vectors vs. Aurora pgvector), embedding model, LLM per task, crawler design
- [ ] Define the MVP scope: what's in v1, and what's explicitly out

**Done when:** someone else could read architecture.md and understand how the pieces fit.

---

## Phase 3: Crawler and raw storage

**Goal:** B-CU pages land in S3 automatically, politely, and without duplicates.

**You'll learn:** serverless functions, workflow orchestration, retries, idempotency.
**AWS services:** S3, Lambda, Step Functions, EventBridge Scheduler, CloudWatch Logs.

- [ ] CDK stack: an S3 bucket with versioning, encryption, and **Block Public Access** on
- [ ] Lambda `fetch_page`: downloads one URL and saves the raw HTML or PDF to S3 with metadata (URL, fetch time, content hash)
- [ ] Step Functions workflow: read the URL list → a **Map state with concurrency 1** → `fetch_page` → a **Wait state of 120 seconds** (respects the catalog's crawl-delay)
- [ ] Skip unchanged pages: compare the content hash with the last saved version
- [ ] Retries with backoff on failures, plus a **dead-letter path** for URLs that keep failing
- [ ] Run it for your MVP programs only, then check the S3 objects by hand

**Done when:** one Step Functions run fills S3 with your MVP pages, and a second run downloads nothing new.

---

## Phase 4: Processing and indexing

**Goal:** turn raw pages into clean text, chunks, and searchable vectors.

**You'll learn:** event-driven pipelines, document AI, embeddings, vector search.
**AWS services:** S3 event notifications, SQS, Lambda, Textract, Bedrock (embeddings), S3 Vectors.

- [ ] When a new raw object lands in S3, it triggers processing (S3 event → **SQS queue** → Lambda). The queue lets you absorb bursts and retry failures.
- [ ] Lambda `clean_html`: strips navigation and converts to Markdown, saved under `clean/`
- [ ] **Textract** for PDFs (academic calendars, handbook). Find out first whether they're text PDFs or scans.
- [ ] Lambda `chunk_and_embed`: splits by heading, calls a **Bedrock embedding model**, and writes vectors plus metadata (URL, program, catalog year) to **S3 Vectors**
- [ ] Unit tests for cleaning and chunking (pytest, with saved HTML fixtures, no AWS calls)

**Done when:** a similarity query for "computer science credit hours" returns the right chunk.

---

## Phase 5: Prototype the RAG answer

**Goal:** ask a question, get a cited answer. Prove the core works before building an API around it.

**You'll learn:** how RAG actually works, prompting, LLM calls through Bedrock.
**AWS services:** Bedrock (Claude), S3 Vectors.

- [ ] Local Python script: embed the question → query S3 Vectors (filtered by program and catalog year) → send the top chunks to Claude on Bedrock → print the answer with source URLs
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
- [ ] Rate limiting: API Gateway throttling plus a per-user daily question count in DynamoDB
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
- [ ] **EventBridge Scheduler** runs the crawler weekly; only changed pages get reprocessed
- [ ] CloudWatch dashboard: requests, errors, latency, tokens, and cost per day
- [ ] Alarms: Lambda errors, failed crawler runs, daily spend

**Done when:** merging a PR deploys automatically and the weekly crawl runs without you.

---

## Phase 10: Measure and compare

**Goal:** numbers for your resume, plus a managed-vs-custom comparison.

**You'll learn:** evaluation, experiment design.
**AWS services:** Bedrock Knowledge Bases (for comparison).

- [ ] Turn your Phase 1 questions into an eval set and measure retrieval hit rate and answer accuracy
- [ ] Try one change at a time (chunk size, metadata filters, model, prompt) and record results
- [ ] **Experiment:** build the same thing with a **Bedrock Knowledge Base** and its web crawler (check that it respects the crawl-delay first!), run the same eval, and compare accuracy, cost, and effort. Then tear it down.
- [ ] Measure p50/p95 latency and cost per question

**Done when:** you have a results table you can explain in an interview.

---

## Phase 11: Launch and feedback

- [ ] Thumbs up/down on every answer, saved to DynamoDB
- [ ] Let 5–10 classmates use it; collect what breaks
- [ ] Final README: architecture diagram, AWS services used and why, results, screenshots
- [ ] Resume bullets from your real numbers
- [ ] Optional: take the AWS Certified Cloud Practitioner or Solutions Architect – Associate exam
