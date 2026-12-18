"""Ask WildcatPath a question from the terminal (Phase 5 prototype).

Uses the same chat flow as the chat Lambda: wildcatpath_core.chat.answer_question
(search, keyword rewrite, second search, merge, cited answer).

Model settings come from .env (never commit it; it is in .gitignore):
    WILDCATPATH_PROVIDER=openai | bedrock
    WILDCATPATH_MODEL_ID=<model id>
    WILDCATPATH_OPENAI_BASE_URL=https://.../v1     (openai provider only)
    WILDCATPATH_OPENAI_API_KEY=...                 (openai provider only)

Run from the repo root:
    AWS_PROFILE=wildcatpath-dev python scripts/ask.py "How much is tuition?"
    ... --search-only       show what the search finds, no model call
    ... --no-rewrite        search with the question only
    ... --year 2024-2025    only that catalog (plus the www pages)
    ... --model <id> / --provider <name>
    python scripts/ask.py --list-models     # what the openai provider offers

Costs: two Retrieves ($0.002) plus two model calls per question; --no-rewrite halves that.
"""

import argparse
import os
import sys
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "core"))
from wildcatpath_core.answer import context_block, sources_from_results  # noqa: E402
from wildcatpath_core.chat import answer_question  # noqa: E402
from wildcatpath_core.providers import kb_search, make_complete, openai_request  # noqa: E402

KNOWLEDGE_BASE_ID = "TDRFPL3DDC"  # output of the WildcatPath-Knowledge stack
BEDROCK_DEFAULT_MODEL = "us.anthropic.claude-haiku-5-5"


def load_dotenv(path: Path = REPO_ROOT / ".env") -> None:
    """Read KEY=value lines from .env into the environment (no extra library)."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def main() -> None:
    load_dotenv()
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("question", nargs="?")
    parser.add_argument("--year", help="catalog year, e.g. 2024-2025")
    parser.add_argument("--provider", choices=["bedrock", "openai"],
                        default=os.environ.get("WILDCATPATH_PROVIDER", "bedrock"))
    parser.add_argument("--model", help="model id (default: WILDCATPATH_MODEL_ID, or Haiku on Bedrock)")
    parser.add_argument("--search-only", action="store_true", help="show the sources, skip the model")
    parser.add_argument("--no-rewrite", action="store_true", help="search with the question only")
    parser.add_argument("--list-models", action="store_true", help="list the openai provider's models")
    args = parser.parse_args()

    base_url = os.environ.get("WILDCATPATH_OPENAI_BASE_URL", "")
    api_key = os.environ.get("WILDCATPATH_OPENAI_API_KEY", "")
    if args.list_models:
        for model in sorted(m["id"] for m in openai_request(base_url, api_key, "/models")["data"]):
            print(model)
        return
    if not args.question:
        parser.error("a question is required")

    search = kb_search(KNOWLEDGE_BASE_ID, args.year)
    if args.search_only:
        sources = sources_from_results(search(args.question))
        for s in sources:
            print(f"[{s.number}] score {s.best_score:.2f}  {s.url}  ({len(s.chunks)} chunks)")
        print("\n--- what the model would read ---\n")
        print(context_block(sources))
        return

    model_id = args.model or os.environ.get("WILDCATPATH_MODEL_ID") or BEDROCK_DEFAULT_MODEL
    complete = make_complete(args.provider, model_id, base_url, api_key)
    reply = answer_question(args.question, search=search, complete=complete,
                            today=date.today().isoformat(), rewrite=not args.no_rewrite)
    if reply.keywords:
        print(f"(search keywords: {reply.keywords})\n")
    print(reply.answer)
    if reply.sources:
        print("\nSources:")
        for s in reply.sources:
            print(f"[{s.number}] {s.url}")
    print(f"\n({args.provider} {model_id})")


if __name__ == "__main__":
    main()
