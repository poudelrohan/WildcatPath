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
- [x] `git init`, first commit, push to a new GitHub repo

---

## Phase 0.5: AWS account setup (do this before ANY other AWS work)

**Goal:** a safe AWS account that can't surprise you with a bill. 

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
- [x] Pick the MVP programs: **Computer Science, B.S.** and **Computer Engineering, B.S.** (2025–27 catalog only)
- [x] Write 20–30 real student questions with source URLs: 33 in data-audit.md (a few answers still TBD)

**Done when:** every question points to the exact page that answers it.

---

## Phase 2: Design

**Goal:** decide how the AWS system fits together, and write it down before coding.

**You'll learn:** cloud architecture, NoSQL data modeling, writing ADRs.

- [x] Finalize the diagram in [architecture.md](architecture.md)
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
- [ ] Bedrock model access: the Anthropic form returns "account not authorized" and every model (Nova too) is `NOT_AUTHORIZED`, so it needs an AWS support case. Meanwhile Phase 5 uses Gemini through its OpenAI-compatible API
- [x] One-file test: metadata files go at `meta/<full S3 key>.metadata.json`, and `Retrieve` returns `source_url` (2026-12-17)
- [x] Metadata files: `fetch_page` writes `meta/<raw key>.metadata.json` (e.g. `meta/raw/www/osas/tuition.html.metadata.json`) with `source_url` and `site`. A small helper in `wildcatpath_core` builds the key and the JSON, with unit tests.
- [x] Backfill metadata files for the 202 pages already in `raw/www/` (one-time script, since removed: `fetch_page` now writes them)
- [x] CDK stack `WildcatPath-Knowledge`: an IAM role that can only read `raw/` and `meta/`, a Knowledge Base with `type: MANAGED`, and an S3 data source limited to `raw/www/` and `raw/catalog/`
- [x] First sync (ingestion job); check it reports no failed files (2026-12-17: 202 scanned, 202 indexed, 0 failed)
- [x] `Retrieve` test on www pages: tuition, financial aid, drop deadline, library, ID card and the CS program all return the right page with its cookman.edu URL; the `site` filter works (2026-12-17)
- [x] `Retrieve` test (2026-12-18): CS and CE catalog pages saved as Markdown in `inbox/catalog/2025-2027/`, uploaded with `scripts/upload_catalog.py`; 5/5 catalog questions correct (prerequisites, credit hours, semester plan, gen ed)
- [ ] Quality check: run `Retrieve` on ~10 audit questions. If menus or footers crowd the results, add a cleaning step that writes Markdown to `clean/` and point the Knowledge Base there instead
- [ ] Crawl workflow: last step starts a Knowledge Base sync, so the weekly crawl keeps the index fresh

**Done when:** a `Retrieve` call for "computer science credit hours" returns the right chunk with its source URL, and a re-crawl + sync updates only changed pages.

---

## Phase 5: Prototype the RAG answer

**Goal:** ask a question, get a cited answer. Prove the core works before building an API around it.

**You'll learn:** how RAG actually works, prompting, LLM calls through Bedrock.
**AWS services:** Bedrock (Claude, Converse API), Bedrock Knowledge Bases (`Retrieve`).

- [x] Local Python script `scripts/ask.py`: `Retrieve` → keyword rewrite → second `Retrieve` → merge → answer with numbered source URLs. Model is a setting (Bedrock or any OpenAI-compatible API; Gemini for now)
- [x] Prompt rules (`core/wildcatpath_core/prompts.py`): answer only from the given sources, always cite, say "I don't know" otherwise, use today's date for "this semester"
- [x] Run 10 of your audit questions (2026-12-17): 6/10 at first; misses were search wording ("school email" vs "CIT Help Desk"). With the keyword rewrite: 9/10. The miss (CS credits) waits for the catalog pages

**Done when:** most questions about one program get correct, cited answers.

---

## Phase 6: API and auth

**Goal:** a secure, deployed chat API.

**You'll learn:** serverless APIs, authentication with JWTs, least-privilege IAM.
**AWS services:** API Gateway (HTTP API), Cognito (Google sign-in), Lambda, DynamoDB, SSM Parameter Store. Decision: [ADR 0004](decisions/0004-chat-api-and-sign-in.md).

- [x] Chat flow moved into `wildcatpath_core.chat` (shared by `ask.py` and the Lambda), with tests
- [x] **Cognito** user pool with **Google sign-in** (any Google account) and the hosted sign-in page (`WildcatPath-Auth`, 2026-12-18). Test sign-in from the terminal: `scripts/get_token.py`
- [x] `POST /chat`: the `wildcatpath-chat` Lambda behind an HTTP API with a Cognito JWT authorizer (`WildcatPath-Api`). Streaming can come in Phase 7 if answers feel slow
- [x] **DynamoDB** `wildcatpath-usage` table for daily question counts (on-demand billing, TTL). Chat history and progress wait for Phases 7–8
- [x] Every Lambda gets its own IAM role with **only** the permissions it needs (chat: `dynamodb:UpdateItem`, `bedrock:Retrieve` on our KB, `ssm:GetParameters` on `/wildcatpath/chat/*`, `bedrock:InvokeModel` on approved models; checked by a unit test)
- [x] Rate limiting, three layers: API Gateway throttling, a per-user daily question count, and a global daily cap. A must: anyone with a Google account can sign up, and every question costs money
- [x] Model settings in SSM (provider, model ID, base URL; API key as SecureString), so switching to Bedrock later is a parameter change
- [x] Checked by hand against the deployed stack (2026-12-18): signed-in question → 200 with a cited answer; no token or a fake token → 401; other paths → 404; counters go up per user and overall
- [ ] Automated integration tests against the deployed dev stack (Phase 9 CI)

**Done when:** a signed-in user can chat via curl, and an unsigned request is rejected.

---

## Phase 7: Frontend

**Goal:** a web app students can actually use.

**You'll learn:** full-stack development, hosting on a CDN, streaming UIs.
**AWS services:** Amplify Hosting (Gen 3), Cognito.

- [x] React (Vite) app in `web/`: chat page with cited answers; each `[n]` is a marker that links to its source page
- [x] Google sign-in through Cognito (OIDC code flow with PKCE, `oidc-client-ts`); the API allows browser calls only from the site's origins (CORS)
- [x] Chat history kept in the browser (moves to the server in Phase 7.5)
- [x] Preview on Amplify Hosting: https://preview-udvq--wildcatpath.amplify.app
- [x] Sign in and ask a real question on the preview
- [ ] Streamed answers (later, if answers feel slow)

**Done when:** you can sign in and chat from your phone.

## Phase 7.5: Memory and saved chats

**Goal:** WildcatPath remembers what you tell it about yourself ("I'm a CS junior", "I got a B in Calculus I") across days, and chats are saved on the server.

**You'll learn:** structured output from an LLM, merging facts, multi-turn chat, DynamoDB key design.
**AWS services:** DynamoDB, API Gateway, Lambda.

- [x] ADR 0005: what is stored, why, and every delete option (reverses ADR 0004's "no chat text stored")
- [x] `wildcatpath-users` table: profile/memory, conversations and messages, keyed by the Cognito `sub` (never by anything the browser sends)
- [x] API: list, open and delete chats; view, edit and delete memory; delete everything
- [x] **(You write)** the rewrite step also returns the facts the student stated about themselves, in fixed fields (major, classification, catalog year, GPA, courses with status and grade, notes)
- [x] **(You write)** merge rules: newer facts replace older ones; each fact keeps when it was said
- [x] Memory and the last few messages go into the prompt, so follow-ups ("what about spring?") work
- [x] Website: chat list from the server, a "What WildcatPath remembers" page, settings with memory on/off
- [x] Delete buttons that work separately: one chat, all chats (memory kept), one fact, all memory (chats kept), everything
- [ ] Before real students: switch to a paid model tier (SSM settings only), recheck the privacy notes

**Done when:** you tell it your major one day, and days later "show me my 4-year journey" knows it.

## Phase 7.6: Design and accessibility pass

- [x] Redesign with a B-CU feel (maroon and gold), with no university logo, seal or mascot art, and the "unofficial" note kept
- [x] Settings, buttons and layout polish; mobile check
- [ ] Accessibility audit: keyboard only, screen reader, contrast, reduced motion *(contrast checked, reduced motion respected, dialogs and switch are Radix; keyboard-only and screen reader passes still to do)*
- [x] Production deploy on Amplify (needs your yes) (2026-12-18: https://wildcatpath.amplify.app)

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
- [ ] Final README: architecture diagram, AWS services used and why, results, screenshots *(diagram and services done 2026-12-18; results and screenshots after the Phase 10 evals)*
- [ ] Resume bullets from your real numbers
- [ ] Optional: take the AWS Certified Cloud Practitioner or Solutions Architect – Associate exam
