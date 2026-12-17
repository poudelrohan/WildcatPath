"""Phase 5 prototype: ask WildcatPath a question from the terminal.

Flow (ADR 0003): Retrieve the top chunks from the Knowledge Base, then send them
with the question to a model, then print the answer and its numbered sources.

Two ways to reach a model (--provider):
  bedrock  Bedrock's Converse API (default model: Claude Haiku 5.5)
  openai   any OpenAI-compatible API, e.g. Nebius. Settings come from .env:
             WILDCATPATH_OPENAI_BASE_URL=https://.../v1
             WILDCATPATH_OPENAI_API_KEY=...        (never commit this; .env is in .gitignore)
             WILDCATPATH_MODEL_ID=<model name>

Run from the repo root:
    AWS_PROFILE=wildcatpath-dev python scripts/ask.py "How much is tuition?" --search-only
    AWS_PROFILE=wildcatpath-dev python scripts/ask.py "How much is tuition?" --provider openai
    python scripts/ask.py --list-models --provider openai     # what the API offers
    ... --year 2024-2025    only that catalog (plus the www pages)
    ... --model <id>        any model the provider offers

Costs: each question is two Retrieves ($0.002: the question, then the rewritten keywords)
plus two model calls (a tiny rewrite, then the answer). --no-rewrite: one of each.
"""

import argparse
import json
import os
import sys
import urllib.request
from datetime import date
from pathlib import Path

import boto3

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "core"))
from wildcatpath_core.answer import (  # noqa: E402
    context_block,
    merge_results,
    search_filter,
    source_list,
    sources_from_results,
)
from wildcatpath_core.prompts import REWRITE_PROMPT, SYSTEM_PROMPT, build_user_message  # noqa: E402

KNOWLEDGE_BASE_ID = "TDRFPL3DDC"  # output of the WildcatPath-Knowledge stack
BEDROCK_DEFAULT_MODEL = "us.anthropic.claude-haiku-5-5"
NUMBER_OF_RESULTS = 6  # chunks per search
MERGED_RESULTS = 8  # chunks sent to the model after merging both searches
MAX_ANSWER_TOKENS = 800  # always set: unset reserves the model's maximum
MAX_REWRITE_TOKENS = 60


def load_dotenv(path: Path = REPO_ROOT / ".env") -> None:
    """Read KEY=value lines from .env into the environment (no extra library)."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def search(question: str, year: str | None) -> list[dict]:
    config = {"numberOfResults": NUMBER_OF_RESULTS}
    query_filter = search_filter(year)
    if query_filter:
        config["filter"] = query_filter
    response = boto3.client("bedrock-agent-runtime").retrieve(
        knowledgeBaseId=KNOWLEDGE_BASE_ID,
        retrievalQuery={"text": question},
        # A managed KB rejects vectorSearchConfiguration (ADR 0003 "Checks").
        retrievalConfiguration={"managedSearchConfiguration": config},
    )
    return response["retrievalResults"]


def ask_bedrock(model_id: str, system: str, user_message: str, max_tokens: int) -> tuple[str, str]:
    response = boto3.client("bedrock-runtime").converse(
        modelId=model_id,
        system=[{"text": system}],
        messages=[{"role": "user", "content": [{"text": user_message}]}],
        inferenceConfig={"maxTokens": max_tokens, "temperature": 0},
    )
    usage = response["usage"]
    text = response["output"]["message"]["content"][0]["text"]
    return text, f"{usage['inputTokens']} in / {usage['outputTokens']} out tokens"


def openai_request(path: str, body: dict | None = None) -> dict:
    base_url = os.environ.get("WILDCATPATH_OPENAI_BASE_URL", "").rstrip("/")
    api_key = os.environ.get("WILDCATPATH_OPENAI_API_KEY", "")
    if not base_url or not api_key:
        sys.exit("Set WILDCATPATH_OPENAI_BASE_URL and WILDCATPATH_OPENAI_API_KEY in .env first.")
    request = urllib.request.Request(
        base_url + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def ask_openai(model_id: str, system: str, user_message: str, max_tokens: int) -> tuple[str, str]:
    response = openai_request("/chat/completions", {
        "model": model_id,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user_message},
        ],
        "max_tokens": max_tokens,
        "temperature": 0,
    })
    usage = response.get("usage", {})
    text = response["choices"][0]["message"]["content"]
    return text, f"{usage.get('prompt_tokens')} in / {usage.get('completion_tokens')} out tokens"


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("question", nargs="?")
    parser.add_argument("--year", help="catalog year, e.g. 2024-2025")
    parser.add_argument("--provider", choices=["bedrock", "openai"],
                        default=os.environ.get("WILDCATPATH_PROVIDER", "bedrock"))
    parser.add_argument("--model", help="model id (default: WILDCATPATH_MODEL_ID, or Haiku on Bedrock)")
    parser.add_argument("--search-only", action="store_true", help="show the sources, skip the answer")
    parser.add_argument("--no-rewrite", action="store_true", help="search with the question only")
    parser.add_argument("--list-models", action="store_true", help="list the openai provider's models")
    args = parser.parse_args()

    if args.list_models:
        for model in sorted(m["id"] for m in openai_request("/models")["data"]):
            print(model)
        return
    if not args.question:
        parser.error("a question is required")

    model_id = args.model or os.environ.get("WILDCATPATH_MODEL_ID")
    if not model_id:
        if args.provider == "openai" and not args.search_only:
            sys.exit("Pick a model: --model <id> or WILDCATPATH_MODEL_ID in .env (see --list-models).")
        model_id = BEDROCK_DEFAULT_MODEL
    if not args.search_only and not SYSTEM_PROMPT.strip():
        sys.exit("SYSTEM_PROMPT in core/wildcatpath_core/prompts.py is empty: write it first.")

    ask = ask_openai if args.provider == "openai" else ask_bedrock
    results = search(args.question, args.year)
    if not args.no_rewrite:
        # Search again with the words the pages would use, then keep the best chunks of both.
        keywords, _ = ask(model_id, REWRITE_PROMPT, args.question, MAX_REWRITE_TOKENS)
        keywords = keywords.strip().splitlines()[0] if keywords.strip() else ""
        print(f"(search keywords: {keywords})\n")
        if keywords:
            results = merge_results(results, search(keywords, args.year), limit=MERGED_RESULTS)
    sources = sources_from_results(results)
    if not sources:
        print("No sources found.")
        return

    if args.search_only:
        for s in sources:
            print(f"[{s.number}] score {s.best_score:.2f}  {s.url}  ({len(s.chunks)} chunks)")
        print("\n--- what the model would read ---\n")
        print(context_block(sources))
        return

    user_message = build_user_message(args.question, context_block(sources), today=date.today().isoformat())
    answer, usage = ask(model_id, SYSTEM_PROMPT, user_message, MAX_ANSWER_TOKENS)
    print(answer)
    print("\nSources:")
    print(source_list(sources))
    print(f"\n({args.provider} {model_id}: {usage})")


if __name__ == "__main__":
    main()
