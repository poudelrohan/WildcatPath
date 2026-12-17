# WildcatPath

An **unofficial** AI assistant for Bethune-Cookman University (B-CU) students. It answers questions about degree requirements for majors and minors, tracks each student's progress toward their degree, and answers general questions about the university using information gathered from B-CU's public website.

> WildcatPath is a student project. It is not affiliated with or endorsed by Bethune-Cookman University. Always confirm requirements with your academic advisor and the official catalog.

## Status

Phase 0: planning. See [docs/ROADMAP.md](docs/ROADMAP.md).

## Docs

| Doc | What it is |
|---|---|
| [docs/ROADMAP.md](docs/ROADMAP.md) | Step-by-step plan, phase by phase, with what we learn in each |
| [docs/aws-setup.md](docs/aws-setup.md) | Phase 0.5 walkthrough: console setup, CLI/SSO, first CDK stack, code layout |
| [docs/COST.md](docs/COST.md) | What this costs to build and run |
| [docs/crawl-scope.md](docs/crawl-scope.md) | Which main-site pages we crawl and why (202 URLs in `config/`) |
| [docs/data-audit.md](docs/data-audit.md) | Which B-CU pages hold useful data, and in what format |
| [docs/architecture.md](docs/architecture.md) | System design (filled in during Phase 2) |
| [docs/decisions/](docs/decisions/) | Architecture Decision Records: why we chose X over Y |

## Planned stack (AWS-first; not final until Phase 2)

- **Infrastructure as code:** AWS CDK (Python)
- **Ingestion:** Step Functions + Lambda crawler → S3 → Bedrock Knowledge Base sync
- **Search:** Bedrock Managed Knowledge Base (parsing, chunking, embeddings and vector store all managed)
- **AI:** Claude on Amazon Bedrock
- **App:** API Gateway / Lambda, DynamoDB, Cognito, Next.js on Amplify Hosting
- **Ops:** EventBridge Scheduler, CloudWatch, GitHub Actions with OIDC
