# 0003: Bedrock Managed Knowledge Base for parsing, chunking, embedding and search

Date: 2026-12-17
Status: proposed

## Context

The crawler works: one Step Functions run saves all 202 main-site URLs to `raw/www/`, and a second run skips them all as unchanged ([ADR 0002](0002-dynamodb-crawl-state.md)). The next step is turning those files into something the chatbot can search.

The original plan (Phase 4) was to build that pipeline ourselves: an S3 event → SQS → a `clean_html` Lambda, Textract for PDFs, and a `chunk_and_embed` Lambda writing vectors to S3 Vectors. That's five or six pieces to build, test and pay for, before the chatbot answers a single question.

What we need from search:
- Find the right chunk for questions like "how many credit hours is the CS degree?"
- Filter by catalog year (2024–25 vs 2025–27), because requirements differ.
- Link every answer back to the real cookman.edu page, not an S3 path.
- Re-index only what changed after the weekly crawl.
- Stay at cents per month while building, and be defined in CDK like everything else.

## Options considered

1. **Build it ourselves** (the original plan): SQS, Lambdas, Textract, Titan embeddings, S3 Vectors.
   - Pros: full control over cleaning and chunking; cheapest per question (no per-search fee); teaches how RAG works inside.
   - Cons: the most code and infrastructure; weeks before the first answer; we'd be maintaining parsing code for PDFs and tables.
2. **Customer-managed Knowledge Base + S3 Vectors**: Bedrock parses, chunks and embeds; we create and own the S3 Vectors index.
   - Pros: no pipeline code; we choose the chunking strategy (fixed, hierarchical, semantic) and embedding model; no per-search Knowledge Base fee.
   - Cons: we still create and wire up the vector bucket, index and their IAM permissions; chunking choices are ours to tune.
3. **Managed Knowledge Base** (`type: MANAGED`): Bedrock handles parsing, chunking, embedding and the vector store. We give it an IAM role and point it at S3.
   - Pros: the least to build; no vector store to choose or manage; parsing, embedding and reranking are included in the price; supports `.metadata.json` files for filters and source links; supported by CloudFormation (`AWS::Bedrock::KnowledgeBase` with `Type: MANAGED`), so it fits our CDK rule.
   - Cons: a per-search fee (about $1 per 1,000 `Retrieve` calls); chunking is fixed (300 tokens, 20% overlap) unless we switch to a custom embedding model; the vector store is hidden, so less to learn there; `RetrieveAndGenerate` isn't offered, only `Retrieve` (fine, we write our own prompt anyway).
4. **Any Knowledge Base on OpenSearch Serverless**: rejected, because it bills $100+/month even when idle ([COST.md](../COST.md) cost traps).

## Decision

We chose **option 3, a Managed Knowledge Base**, because it gets us to a working, cited answer fastest, and at our size it costs cents. The parts we care most about learning (prompts, evaluation, the chat API, the degree-progress feature) stay ours.

How it fits together:
- **Our crawler stays.** We don't use the Knowledge Base's built-in web crawler: ours is already polite (one request at a time, 1 s apart), skips the catalog, and tracks changes in DynamoDB.
- **The data source is S3**, through the managed S3 connector, limited with `inclusionPrefixes` to `raw/www/` and `raw/catalog/`. No `clean/` step for now: the managed parser keeps HTML structure. We add `clean/` only if menus and footers show up in search results (see Consequences).
- **Metadata files** live under their own prefix, `meta/`, so `raw/` stays "exact bytes we downloaded" ([ADR 0001](0001-s3-layout.md)). `fetch_page` writes one per page with `source_url` and `site` (`www` or `catalog`); catalog uploads also get `catalog_year`. The exact file layout under `metadataFilesPrefix` gets confirmed against the [managed S3 connector docs](https://docs.aws.amazon.com/bedrock/latest/userguide/kb-managed-ds-s3.html) before we build it.
- **Embeddings are managed** (`embeddingModelType: MANAGED`). This can't be changed after creation; switching later means a new Knowledge Base and a re-sync, which is cheap at our size.
- **Sync after each crawl:** the crawl workflow's last step starts an ingestion job, which only re-processes changed files.
- **The chatbot calls `Retrieve`** (filtered by `catalog_year` when it matters), then sends the chunks to Claude through the Converse API with our own prompt. We don't use classic Bedrock Agents: it's in maintenance mode and closed to new customers.

## Consequences

- Easier: no SQS queue, Textract, `clean_html` or `chunk_and_embed` Lambdas, and no vector store to run. Phase 4 shrinks to a CDK stack plus metadata files.
- Easier: PDFs (calendars, handbook) are parsed by the managed parser with no extra service.
- Harder: every search costs money (about $1 per 1,000). Phase 6's per-user daily question limit becomes a must, not a nice-to-have.
- Harder: chunking isn't tunable. If evals show chunks splitting requirement tables badly, our options are a custom embedding model (which unlocks fixed-size chunking settings) or moving to option 2.
- Risk: navigation menus and footers on every B-CU page might crowd search results. Phase 4 includes a check on about 10 audit questions; if it's bad, we add a cleaning step that writes to `clean/` and point the Knowledge Base there.
- Phase 10 changes: instead of comparing "custom vs. Knowledge Base", we compare this Managed Knowledge Base against a customer-managed one on S3 Vectors (option 2), using the same eval set.
- Revisit if: search volume makes the per-search fee matter (around 20,000 questions/month ≈ $20), evals show chunking is the bottleneck, or the managed service lacks something we need.

## Checks (2026-12-17)

- **Prices, confirmed** from the AWS Price List API (service code `AmazonBedrockAgentCore`, `us-east-1`): storage **$5.00 per GB-month**, `Retrieve` **$0.001 per query**, agentic retrieval $0.004 per query (we don't plan to use it). No minimum or idle charge is listed.
- **Region, confirmed:** the price list has Managed Knowledge Base rates for `us-east-1`, and CloudFormation there accepts `Type: MANAGED`.
- **Claude Haiku 5.5:** listed in `us-east-1`, called through the inference profile `us.anthropic.claude-haiku-5-5`. Our account is **not authorized yet** (`authorizationStatus: NOT_AUTHORIZED`), so the one-time Anthropic use-case form has to be submitted in the Bedrock console before Phase 5.
- **Metadata files, partly confirmed** ([managed S3 connector docs](https://docs.aws.amazon.com/bedrock/latest/userguide/kb-managed-ds-s3.html)):
  - Name: `<file name>.metadata.json`, e.g. `tuition.html.metadata.json`. Max 10 KB.
  - Format: `{"metadataAttributes": {"source_url": {"value": {"type": "STRING", "stringValue": "https://..."}}}}`. Numbers use `"type": "NUMBER", "numberValue": ...`.
  - Don't start our own attribute names with `_`: the service reserves those (`_source_uri`, `_data_source_id`).
  - Filters on a managed KB support `equals`, `in`, `notIn`, `greaterThan` and `lessThan`, but not `startsWith` or `stringContains`. So `catalog_year` must be an exact string like `"2024-2025"`.
  - **Layout, tested 2026-12-17:** with `metadataFilesPrefix: "meta/"`, the metadata file goes under `meta/` + **the page's full S3 key**, e.g. `meta/raw/www/osas/tuition.html.metadata.json`. A copy at `meta/www/...` (without `raw/`) was ignored.
  - **Our attributes come back in `Retrieve`:** `source_url` and `site` appear in each result's `metadata`, next to Bedrock's own `_`-prefixed fields (`_source_uri` is the S3 address, `_file_type`, `_document_title`). The managed parser also detects tables: results carry `_table_section_title`, e.g. "Summer Tuition 2025 - 2026".
- **Retrieve on a managed KB** takes `retrievalConfiguration.managedSearchConfiguration` (`numberOfResults`, `filter`). The usual `vectorSearchConfiguration` is rejected with a ValidationException.
- **Full sync, 2026-12-17:** 202 documents and 202 metadata files scanned, 0 failed. Sample questions (tuition, financial aid, drop deadline, library, ID card, CS program) all returned the right page first; a `site = "www"` filter works.

