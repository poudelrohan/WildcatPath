# WildcatPath infrastructure (AWS CDK, Python)

Five stacks, all in `us-east-1`:

| Stack | What's in it |
|---|---|
| `WildcatPath-Storage` | The data bucket (`raw/`, `meta/`) and the crawler's pages table |
| `WildcatPath-Crawler` | Step Functions workflow `wildcatpath-crawl-www` + the `fetch_page` Lambda |
| `WildcatPath-Knowledge` | Bedrock Managed Knowledge Base over `raw/www/` and `raw/catalog/` |
| `WildcatPath-Auth` | Cognito user pool with Google sign-in; allowed site addresses in `SITE_ORIGINS` |
| `WildcatPath-Api` | HTTP API (JWT check, CORS, throttling), chat and account Lambdas, users and usage tables |

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt -r requirements-dev.txt
.venv/bin/python -m pytest                                   # template tests
PATH="$PWD/.venv/bin:$PATH" AWS_PROFILE=wildcatpath-dev npx cdk diff
PATH="$PWD/.venv/bin:$PATH" AWS_PROFILE=wildcatpath-dev npx cdk deploy WildcatPath-Auth WildcatPath-Api
```

The Google client ID is read from the repo's `.env` (`GOOGLE_CLIENT_ID`); its secret lives in Secrets Manager. Tables and the bucket are kept (`RETAIN`) if a stack is deleted.
