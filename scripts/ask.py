"""Phase 5 prototype: ask WildcatPath a question from the terminal.

Flow (ADR 0003): Retrieve the top chunks from the Knowledge Base, then send them
with the question to a model through the Converse API, then print the answer
and its numbered sources.

Run from the repo root:
    AWS_PROFILE=wildcatpath-dev python scripts/ask.py "How much is tuition?" --search-only
    AWS_PROFILE=wildcatpath-dev python scripts/ask.py "How much is tuition?"
    ... --year 2024-2025          only that catalog (plus the www pages)
    ... --model <model or inference profile id>

Costs: each question is one Retrieve ($0.001) plus the model call (Haiku: a
fraction of a cent). --search-only skips the model.
"""

import argparse
import os
import sys
from pathlib import Path

import boto3

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
from wildcatpath_core.answer import (  # noqa: E402
    context_block,
    search_filter,
    source_list,
    sources_from_results,
)
from wildcatpath_core.prompts import SYSTEM_PROMPT, build_user_message  # noqa: E402

KNOWLEDGE_BASE_ID = "TDRFPL3DDC"  # output of the WildcatPath-Knowledge stack
# Any Bedrock model works; Phase 6 moves this to SSM /wildcatpath/chat-model-id.
DEFAULT_MODEL = os.environ.get("WILDCATPATH_MODEL_ID", "us.anthropic.claude-haiku-5-5")
NUMBER_OF_RESULTS = 6
MAX_ANSWER_TOKENS = 800  # always set: unset reserves the model's maximum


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


def ask_model(model_id: str, question: str, context: str) -> tuple[str, dict]:
    if not SYSTEM_PROMPT.strip():
        sys.exit("SYSTEM_PROMPT in core/wildcatpath_core/prompts.py is empty: write it first.")
    response = boto3.client("bedrock-runtime").converse(
        modelId=model_id,
        system=[{"text": SYSTEM_PROMPT}],
        messages=[{"role": "user", "content": [{"text": build_user_message(question, context)}]}],
        inferenceConfig={"maxTokens": MAX_ANSWER_TOKENS, "temperature": 0},
    )
    text = response["output"]["message"]["content"][0]["text"]
    return text, response["usage"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("question")
    parser.add_argument("--year", help="catalog year, e.g. 2024-2025")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--search-only", action="store_true", help="show the sources, skip the model")
    args = parser.parse_args()

    sources = sources_from_results(search(args.question, args.year))
    if not sources:
        print("No sources found.")
        return

    if args.search_only:
        for s in sources:
            print(f"[{s.number}] score {s.best_score:.2f}  {s.url}  ({len(s.chunks)} chunks)")
        print("\n--- what the model would read ---\n")
        print(context_block(sources))
        return

    answer, usage = ask_model(args.model, args.question, context_block(sources))
    print(answer)
    print("\nSources:")
    print(source_list(sources))
    print(f"\n({args.model}: {usage['inputTokens']} in / {usage['outputTokens']} out tokens)")


if __name__ == "__main__":
    main()
