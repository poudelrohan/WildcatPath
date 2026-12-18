# Architecture

What is built and running today. The reasons behind each choice are in [decisions/](decisions/); what's planned next is in [ROADMAP.md](ROADMAP.md).

## Principles

1. **Serverless first:** nothing runs (or bills) when nobody is using it.
2. **Everything in code:** all infrastructure is AWS CDK (Python). No resources created by clicking.
3. **Least privilege:** every Lambda has its own IAM role with only the permissions it needs.
4. **Polite crawling, no evasion:** one request at a time, about 1 second apart, on www.cookman.edu only. The catalog is behind AWS WAF bot control, so it's **not crawled**: its pages are saved by hand and uploaded.
5. **The student owns their data:** memory and chats are keyed by the Cognito user ID, never by anything the browser sends, and every piece can be deleted from the website.

## Diagram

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

## The pieces

| Piece | What it does | Where |
|---|---|---|
| Website | Landing page, chat, saved chats, "What WildcatPath remembers" page | `web/`, Amplify Gen 3 app `wildcatpath` (preview + production) |
| Sign-in | Google through a Cognito user pool; the site gets a JWT with PKCE | `WildcatPath-Auth` |
| API | HTTP API with a JWT authorizer on every route, CORS for the site's addresses only, 5 req/s per stage and 2 req/s on `POST /chat` | `WildcatPath-Api` |
| Chat Lambda | Daily limits → memory and recent messages → two Knowledge Base searches → answer → save the turn and new facts | `functions/chat`, flow in `core/wildcatpath_core/chat.py` |
| Account Lambda | List, open and delete chats; view, edit, switch off and delete memory; delete everything | `functions/account` |
| Knowledge Base | Bedrock **Managed** Knowledge Base: parsing, chunking, embeddings and the vector store are all managed. Indexes `raw/www/` and `raw/catalog/`; each file has a metadata file with its real address, site and catalog year | `WildcatPath-Knowledge` |
| Model | Gemini `gemini-3.5-flash-lite` through its OpenAI-compatible API. Provider, model and key live in SSM, so switching to Claude on Bedrock is a settings change | `core/wildcatpath_core/providers.py` |
| Crawler | Step Functions reads `config/www-seed-urls.txt` and calls `fetch_page` for one URL at a time with a 1-second wait; unchanged pages are skipped by content hash | `WildcatPath-Crawler` |
| Catalog upload | Hand-saved Markdown pages in `inbox/catalog/<year>/` (not in git) go to `raw/catalog/<year>/` with metadata, then a Knowledge Base sync | `scripts/upload_catalog.py` |

## Data

| Store | Key | Holds |
|---|---|---|
| S3 `wildcatpath-data-<account>` | `raw/www/<path>`, `raw/catalog/<year>/<file>.md`, `meta/<raw key>.metadata.json` | Pages exactly as fetched or saved, and their metadata |
| DynamoDB `wildcatpath-pages` | page URL | Crawl state: content hash, S3 key, status |
| DynamoDB `wildcatpath-usage` | `user#<sub>#<day>`, `global#<day>` | Question counts (30 per person, 300 total per day); expire after a few days |
| DynamoDB `wildcatpath-users` | `USER#<sub>` + `PROFILE` / `CONV#<id>` / `MSG#<id>#<time>#<n>` | Memory (major, year, catalog year, GPA, courses, notes) and chats; chats expire after 180 days |

## Safety and privacy

- No AWS keys anywhere: the CLI uses `aws login`; Lambdas use their roles.
- The Gemini key is a SecureString in SSM; the Google client secret is in Secrets Manager.
- Logs record sizes, counts and timings, never question or answer text.
- A failed answer doesn't use up one of the student's daily questions.
- Before real students use it: move the model to a paid tier (free-tier prompts may be used by the provider), and review the privacy notes in [ADR 0005](decisions/0005-memory-and-saved-chats.md).
