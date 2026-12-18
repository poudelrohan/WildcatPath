# WildcatPath cost estimate (AWS edition)

Rewritten 2026-12-16 for the AWS-first plan; updated 2026-12-17 for the Managed Knowledge Base ([ADR 0003](decisions/0003-managed-knowledge-base.md)). AWS prices are approximate list prices for `us-east-1` and **change often: check each service's pricing page (or the AWS Pricing Calculator) before you build that phase.** Claude prices on Bedrock are set by AWS; check the Bedrock pricing page.

## Summary

| Stage | Monthly cost |
|---|---|
| Building and testing (Phases 0.5–9) | **~$1–5** |
| Small launch (~100 students) | **~$5–40** |
| Bigger launch (~1,000 students) | **~$25–300** |

At this scale almost every AWS service is free or costs pennies. **The LLM is the main cost**, and the real danger is the expensive services listed under "Cost traps" below, which you can avoid.

## 1. AWS infrastructure

| Service | Used for | Pricing basics (approx.) | Our monthly cost |
|---|---|---|---|
| S3 | Raw HTML, PDFs, metadata files | ~$0.023/GB-month | < $0.05 (well under 1 GB) |
| Lambda | Fetch, chat | Always-free tier: 1M requests + 400,000 GB-seconds/month | $0 |
| Step Functions (Standard) | Crawler workflow | ~$0.025 per 1,000 state transitions; 4,000 free/month. **Wait time is free.** | $0 (a crawl of ~300 pages is ~1,500 transitions) |
| EventBridge Scheduler | Weekly re-crawl | 14M free invocations/month | $0 |
| Bedrock Managed Knowledge Base: storage | Parsed, chunked, embedded pages ([ADR 0003](decisions/0003-managed-knowledge-base.md)) | ~$5 per GB of **raw** data per month; parsing, embeddings and reranking included | ~$0.10 (about 17 MB today) |
| Bedrock Managed Knowledge Base: `Retrieve` | One search per chat question | ~$1 per 1,000 calls | Cents while building; see section 2 |
| DynamoDB (on-demand) | Users, progress, chats, requirements | 25 GB storage always free; pay per request | ~$0 to a few cents |
| Cognito | Sign-in | Free tier covers thousands of monthly active users | $0 |
| API Gateway (HTTP API) | Chat API | ~$1 per million requests | Pennies |
| Amplify Hosting | Frontend | ~$0.01/build minute + ~$0.15/GB served | < $1 |
| CloudWatch Logs | Logs, dashboards | 5 GB free/month, then ~$0.50/GB | $0 if you set log retention (e.g. 14 days) |
| SSM Parameter Store | Config and API settings | Standard parameters are free | $0 (use instead of Secrets Manager's $0.40/secret/month) |
| Route 53 + domain (optional) | Custom domain | ~$0.50/month per hosted zone + ~$14/year for a `.com` | ~$1.70 |

**AWS Free Tier:** new accounts get a credits-based free tier (it changed in 2025). Check what your account received in the Billing console. Those credits likely cover all of Phases 0.5–9.

## 2. LLM (Claude on Amazon Bedrock)

> **Today:** Bedrock model access isn't approved on the account yet, so answers come from Gemini (`gemini-3.5-flash-lite`) through its OpenAI-compatible API, on Google's free tier: $0 for the model. Each question makes two Knowledge Base searches (the question, then keywords), so about $0.002 per question. The Claude numbers below apply after switching back (an SSM setting, no code change).

Reference prices on Anthropic's own API, per 1 million tokens. Bedrock prices are typically similar but **check the Bedrock pricing page** and which models your region offers.

| Model | Input | Output | Use it for |
|---|---|---|---|
| Claude Haiku 5.5 | $0.10 | $0.50 | Chat answers to start, bulk extraction, experiments |
| Claude Sonnet 5.5 | $2.00 | $10.00 | Chat answers if evals show Haiku isn't good enough |
| Claude Opus 5.5 | $4.00 | $20.00 | Probably not needed |

### Cost per chat question

A typical question sends ~5,000 input tokens (system prompt + 5 retrieved chunks + chat history) and gets ~400 back. Each question also makes one Knowledge Base `Retrieve` call (~$0.001).

| Model | Claude per question | + Retrieve | 1,000 questions |
|---|---|---|---|
| Haiku 5.5 | ~$0.0007 | ~$0.001 | ~$1.70 |
| Sonnet 5.5 | ~$0.014 | ~$0.001 | ~$15 |

With Haiku, **the search costs more than the answer**. That's why the per-user daily question limit (Phase 6) matters, and why Phase 10 compares against a customer-managed Knowledge Base on S3 Vectors, which has no per-search fee.

- Thinking tokens are billed as output, so set effort to `low` for chat.
- **Prompt caching** (supported on Bedrock) cuts the cost of the repeated system prompt by ~90%.
- **Bedrock batch inference** is ~50% cheaper for jobs that can wait, like the Phase 8 requirement extraction.

### Monthly scenarios (20 questions per student per month)

Includes the Knowledge Base `Retrieve` fee.

| Users | Questions | Haiku 5.5 | Sonnet 5.5 |
|---|---|---|---|
| Just you, testing + evals | ~500 | ~$0.85 | ~$7.50 |
| 100 students | 2,000 | ~$3.40 | ~$30 |
| 1,000 students | 20,000 | ~$34 | ~$300 |

## 3. ⚠️ Cost traps: services that bill 24/7 even when idle

These are how students get $100+ surprise bills. Avoid them unless you know you need them.

| Trap | Approx. cost | How to avoid |
|---|---|---|
| **NAT Gateway** | ~$32/month + data, just for existing | Don't put Lambdas in a VPC. Nothing in this design needs one. |
| **OpenSearch Serverless** | Often $100+/month minimum | Use S3 Vectors instead |
| **Bedrock Knowledge Base "quick create" (customer-managed)** | Defaults to OpenSearch Serverless (see above) | Our main KB is the Managed type (no store to pick). For the Phase 10 customer-managed experiment, pick **S3 Vectors**, and `cdk destroy` it when done |
| **Managed Knowledge Base searches with no limit** | ~$1 per 1,000 `Retrieve` calls; a bug in a loop or an abused API adds up | Per-user daily question limit (Phase 6), API throttling, and a daily spend alarm |
| **Amazon Kendra** | Hundreds of dollars/month | Don't use it for this project |
| **Aurora / RDS left running** | ~$15–50+/month | Only if you choose Aurora pgvector; turn on scale-to-zero (auto-pause) |
| **CloudWatch logs with no retention** | Grows forever | Set retention on every log group in CDK |
| **Forgotten experiment stacks** | Varies | Everything is in CDK, so `cdk destroy` what you're not using |
| **A crawler bug in a loop** | Lambda + Step Functions charges add up | Map concurrency 1, a max-items limit, and alarms |

## 4. Agents and development tools

- **No paid agent platform needed.** The chatbot is a `Retrieve` call plus a normal Bedrock call that may use a few of our own tools, run inside our Lambda. We pay only for tokens.
- **Claude Code** (this assistant and any subagents) uses your Claude subscription's limits. It isn't billed separately.
- **GitHub + GitHub Actions:** free for public repos.

## 5. Guardrails (set up in Phase 0.5)

- [ ] Root user MFA on; daily work through an IAM admin user with MFA (Identity Center only after leaving the Free plan)
- [ ] **AWS Budget** at $10/month with alerts at 50/80/100%
- [ ] **Cost Anomaly Detection** monitor
- [ ] Tag every resource with `project=wildcatpath` (do it once in CDK) so Cost Explorer shows this project's spend
- [ ] Never commit AWS keys; use `aws login` locally and OIDC in GitHub Actions
- [ ] Phase 6: per-user daily question limit
- [ ] Phase 9: CloudWatch alarm on daily spend

## 6. Bottom line

With serverless services and Haiku 5.5, building everything costs **a few dollars total**, likely covered by AWS free credits. The only way this gets expensive is an always-on service from the traps table, so check that table before adding anything new.
