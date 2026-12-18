# 0004: Chat API with Google sign-in through Cognito, and three layers of rate limits

Date: 2026-12-17
Status: proposed

## Context

Phase 5 works from the terminal: `scripts/ask.py` answered 9 of 10 audit questions correctly with citations (the 10th needs the catalog pages). Phase 6 puts that behind a real, deployed API that only signed-in people can use.

What we need:
- Students sign in without us storing passwords.
- Every question costs money (two Knowledge Base searches at $0.001 each, plus model calls), so one person or one bug must not be able to run up the bill.
- The model stays swappable: Bedrock models are blocked on this account for now (support case pending), so we use Gemini through its OpenAI-compatible API, and switch back with one setting.
- Cents per month while building, all in CDK.

## Decision

**Who can sign in: any Google account** (decided 2026-12-17). Easiest for students to try. The rate limits below are then the only thing protecting the bill, so they are required, not optional.

**Sign-in: Amazon Cognito user pool (Lite tier) with Google as the identity provider**, using Cognito's hosted sign-in page. No password storage of our own. You create the Google OAuth client in the Google Cloud console; its secret never goes in git.

**API: API Gateway HTTP API** with a JWT authorizer that checks the Cognito token, in front of one `chat` Lambda (`POST /chat`). Not streamed for now; a Lambda function URL with streaming can come in Phase 7 if answers feel slow.

**Chat logic: `wildcatpath_core.chat.answer_question`**, shared with `scripts/ask.py`, so the terminal and the API answer the same way. Network adapters live in `wildcatpath_core.providers`.

**Rate limits, three layers:**
1. API Gateway throttling on the stage (a low steady rate and burst): stops floods before Lambda runs.
2. Per-user daily question count in a DynamoDB `wildcatpath-usage` table (atomic counter per user per day, expired by TTL).
3. A global daily question cap in the same table: a cost brake if many accounts or a bug hit the API at once.

**Model settings in SSM Parameter Store:** provider, model ID, and base URL as plain parameters; the API key as a SecureString (free, encrypted with the AWS-managed key). Changing model = changing a parameter, no redeploy.

## Prices checked (AWS Price List API, us-east-1, 2026-12-17)

- Cognito Lite: $0.0055 per monthly active user (tier 1). 100 students ≈ $0.55/month at most.
- API Gateway HTTP API: $1.00 per million requests.
- Lambda, DynamoDB on-demand, SSM standard parameters: effectively free at our volume.

## Consequences

- Anyone with a Google account can sign up, so the per-user and global caps must be in place before the API URL is shared anywhere.
- Gemini's free tier may use prompts to improve Google products. Fine for testing with public pages; before real students use it, switch to paid Gemini or Bedrock.
- Storing chat history is left out for now: we keep only per-day counts, no question text. (Phase 7 can add history if it's worth the privacy cost.)
- The Google OAuth client is set up by hand in the Google Cloud console; its ID and secret are passed to CDK without being committed.
