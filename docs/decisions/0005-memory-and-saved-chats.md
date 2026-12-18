# 0005: Memory and saved chats in DynamoDB

Date: 2026-12-18
Status: proposed

## Context

Phase 7 gave WildcatPath a website, but every question stands alone: chats live only in the browser, and the bot forgets who you are. The goal for Phase 7.5: tell it "I'm a CS junior" one day, ask "show me my 4-year journey" another day, and it knows. Follow-ups like "what about spring?" should work too.

This reverses one line of [ADR 0004](0004-chat-api-and-sign-in.md): the server now stores chat text and facts about the student. For now the only user is the project owner; the design has to be safe enough for real students later.

## Decision

**Memory is structured data the model extracts, not free text.** The rewrite step already reads every question; its JSON reply now also carries the facts the student stated about themselves, in fixed fields (major, minor, classification, catalog year, GPA, courses with status and grade, notes). `wildcatpath_core.memory` checks every value and merges new facts over old ones (newer wins; courses matched by code; notes de-duplicated). Structured data is what Phase 8 needs: a course list can be compared with catalog requirements, sentences can't.

Considered and not chosen for now: **AgentCore Memory long-term memory.** It extracts facts automatically, but as sentences that can't be counted or used as search filters, students can't easily see or fix them, and it may hit the same Bedrock model block as our account. It can be added later for loose context ("worried about finals") beside the structured profile.

**One DynamoDB table, `wildcatpath-users`, one partition per student,** keyed by the Cognito `sub` from the verified token, never by anything the browser sends:

| pk | sk | holds |
|---|---|---|
| `USER#<sub>` | `PROFILE` | `memory` (map), `memory_enabled` |
| `USER#<sub>` | `CONV#<conversation id>` | title, created and updated time |
| `USER#<sub>` | `MSG#<conversation id>#<time>` | role, text, cited sources |

Conversation ids start with their creation time, so they sort by date. One partition per student makes every request a single `Query`, and "delete everything" a query plus deletes. Chats and messages expire after 180 days of no use (TTL); memory doesn't expire, the student deletes it.

**Each request sends the model:** the student's memory (if memory is on), the last 6 messages of the conversation (long answers shortened), the sources and the question. The rewrite step also sees the last 2 messages, so "what about spring?" becomes a full search. Facts are taken only from the new message. A remembered catalog year picks the catalog pages to search when the request names none.

**Deleting, each separate:**

| Action | Route | Deletes | Keeps |
|---|---|---|---|
| Delete one chat | `DELETE /conversations/{id}` | that chat | memory, other chats |
| Delete all chats | `DELETE /conversations` | every chat | memory |
| Forget one fact | `PATCH /memory` `{"forget": [...]}` | that fact | everything else |
| Delete memory | `DELETE /memory` | all facts | chats |
| Delete everything | `DELETE /me` | profile, memory, chats | nothing |

Plus `PATCH /memory` `{"enabled": false}` (stop remembering; known facts stay until deleted) and `{"set": {...}}` (correct a fact, checked like model output). Deleting a fact doesn't edit old chats where it was said; the bot just stops using it.

**Two Lambdas.** `chat` (`POST /chat`) gains read/write on the users table. A new `account` Lambda serves the other routes and can only touch the users table: no Knowledge Base, model or settings access. Stage throttling rises to 5 requests a second (burst 10) so the website can load its lists; `POST /chat` keeps 2 (burst 5). The daily question limits are unchanged.

## Prices checked (AWS Price List API, us-east-1, 2026-12-18)

- DynamoDB on demand: $0.625 per million writes, $0.125 per million reads, first 25 GB of storage free, then $0.25 per GB-month.
- A question writes 3 items and reads about 2 (profile, recent messages): well under a cent per thousand questions.
- AgentCore Memory, for comparison: short-term $1 per GB written, $0.10 per GB-month stored; long-term $0.75 per 1,000 stored facts a month, $0.50 per 1,000 searches.

## Consequences

- Chat text and personal facts (including GPA and grades if the student mentions them) are stored. Encryption at rest is DynamoDB's default; logs still hold only lengths and timings, never text.
- Before real students use it: switch to a paid model tier (SSM settings only; free tiers may use prompts to improve the provider's products), add the "What WildcatPath remembers" page and all delete buttons to the website, and recheck this ADR.
- The model can extract a wrong fact. The memory page, where every fact can be seen, fixed or forgotten, is required, not optional.
- The table is kept if the stack is deleted (`RETAIN`): losing student data by a mistaken `cdk destroy` is worse than an orphan table.
