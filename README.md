# WildcatPath

An unofficial study helper for Bethune-Cookman University (B-CU) students. Ask about deadlines, tuition, financial aid, campus services, or your major's courses, and get a short answer with links to the university pages it came from.

**Live:** https://wildcatpath.amplify.app (sign in with any Google account)

> WildcatPath is a student project. It is not run by or affiliated with Bethune-Cookman University. Answers can be wrong or out of date: confirm anything important with the office the answer names.

## What it does

- **Answers with sources.** Every answer cites the cookman.edu or catalog page it used, as numbered links.
- **Knows the catalog.** The 2025–2027 Computer Science and Computer Engineering degree plans, course descriptions with prerequisites, and the general education requirements.
- **Remembers you.** Tell it "I'm a CS junior" once, and later answers take that into account. You can see, edit, or delete everything it remembers.
- **Saves your chats.** Pick up any chat where you left off, or delete one, all, or everything.
- **Stays cheap and fair.** 30 questions per person per day, 300 for everyone.

## How it works

**Answering a question**

```mermaid
flowchart LR
    student(["🎓 Student"]) --> site["Website<br/>React on Amplify Hosting"]
    site -- "1 · sign in" --> cognito["Cognito"] --> google["Google account"]
    site -- "2 · question + token" --> gateway["API Gateway<br/>checks the token"]
    gateway --> chat["Chat Lambda"]
    gateway --> account["Account Lambda<br/>chats & memory"]
    chat -- "3 · daily limit" --> usage[("Usage table")]
    chat -- "4 · search" --> kb["Bedrock<br/>Knowledge Base"]
    chat -- "5 · write answer" --> llm["Gemini"]
    chat -- "6 · save chat & facts" --> users[("Users table")]
    account --> users
```

**Collecting B-CU pages** (kept separate: the site never crawls while you chat)

```mermaid
flowchart LR
    www(["www.cookman.edu"]) --> crawler["Crawler<br/>Step Functions + Lambda<br/>1 page per second"]
    catalog(["catalog.cookman.edu<br/>pages saved by hand"]) --> upload["upload_catalog.py"]
    crawler --> s3[("S3 bucket<br/>pages + metadata")]
    upload --> s3
    s3 -- "sync" --> kb["Bedrock<br/>Knowledge Base"]
```

**One question, step by step:**

1. **Sign in.** You sign in with Google. Cognito gives the site a token, and every API call carries it.
2. **Ask.** The site sends your question and token. API Gateway rejects anything without a valid token.
3. **Daily limit.** The chat Lambda counts the question (it's given back if the answer fails).
4. **Search.** It searches the Knowledge Base twice: once with your question, once with keywords Gemini picks out of it. That step also notes facts you shared about yourself.
5. **Write the answer.** Gemini answers using only the pages found, plus what it remembers about you and the last few messages, citing each page.
6. **Save.** The chat and any new facts go to the users table, and the site shows the answer with its sources.

## Built with

| Part | Service | Why |
|---|---|---|
| Website | React, Vite, Amplify Hosting | Static site, deploys in seconds, no server to run |
| Sign-in | Amazon Cognito + Google | Anyone with a Google account can sign in; no passwords stored |
| API | API Gateway (HTTP API) + Lambda (Python) | Pay per request; JWT check, CORS and rate limits built in |
| Search | Bedrock Managed Knowledge Base | Parses, chunks, embeds and searches the pages for us |
| Answers | Gemini (`gemini-3.5-flash-lite`) through its OpenAI-compatible API | Bedrock model access isn't approved on the account yet; the provider is a setting, so switching back to Claude on Bedrock needs no code change |
| Data | DynamoDB (on demand), S3 | Memory, chats and daily counters; raw pages |
| Crawler | Step Functions + Lambda | One page at a time, about 1 second apart, unchanged pages skipped |
| Infrastructure | AWS CDK (Python) | Everything is code; nothing created by clicking |

The catalog site (catalog.cookman.edu) is behind bot protection, so it is never crawled. Its pages are saved by hand and uploaded with `scripts/upload_catalog.py`.

## Repo layout

```
core/       shared Python: chat flow, prompts, memory rules, limits, storage (with tests)
functions/  Lambda handlers: chat, account (chats & memory), fetch_page (crawler)
infra/      CDK app: Storage, Crawler, Knowledge, Auth and Api stacks
web/        the website (React + TypeScript)
scripts/    one-off tools: ask a question from the terminal, get a sign-in token,
            set the model settings, upload catalog pages
config/     the list of www.cookman.edu pages the crawler visits
docs/       roadmap, costs, data audit, architecture and decision records
```

## Run it yourself

You need an AWS account, the AWS CLI (signed in with `aws login`), Python 3.12+, Node 20.19+, a Google OAuth client, and a Gemini API key.

```bash
# 1. Infrastructure
cd infra && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt -r requirements-dev.txt
PATH="$PWD/.venv/bin:$PATH" npx cdk deploy --all

# 2. Model settings (reads the API key from the repo's .env, stores it in SSM)
infra/.venv/bin/python scripts/set_chat_settings.py --write

# 3. Collect pages: start the crawler, upload the catalog, then sync
aws stepfunctions start-execution --state-machine-arn <wildcatpath-crawl-www ARN>
infra/.venv/bin/python scripts/upload_catalog.py 2025-2027 --sync

# 4. Website (put the four VITE_ values from the stack outputs in web/.env.local)
cd web && npm install && npm run dev
```

Tests: `cd core && ../infra/.venv/bin/python -m pytest`, the same for `functions/*/tests` and `infra/`, and `npm run build && npm run lint` in `web/`. More detail in [web/README.md](web/README.md) and [infra/README.md](infra/README.md).

## Cost

About **$1–5 a month** while building. The Knowledge Base search is the main cost (about $1 per 1,000 searches); everything else is in the free tier or costs cents. Details: [docs/COST.md](docs/COST.md).

## What's next

- **Degree journey:** pick your major, mark courses done, see what's left and what to take next ([roadmap, Phase 8](docs/ROADMAP.md))
- Weekly automatic re-crawl and Knowledge Base sync (today the crawler is started by hand)
- CI with GitHub Actions, dashboards and alarms
- More majors in the catalog

## Docs

| Doc | What it is |
|---|---|
| [docs/architecture.md](docs/architecture.md) | How the pieces fit, in more detail |
| [docs/ROADMAP.md](docs/ROADMAP.md) | The plan, phase by phase, and what's done |
| [docs/COST.md](docs/COST.md) | What it costs to build and run |
| [docs/data-audit.md](docs/data-audit.md) | Which B-CU pages hold useful data |
| [docs/crawl-scope.md](docs/crawl-scope.md) | Which pages the crawler visits and why |
| [docs/decisions/](docs/decisions/) | Why we chose X over Y |
