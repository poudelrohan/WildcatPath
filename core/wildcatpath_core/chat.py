"""The chat flow: one question in, one cited answer out.

Shared by scripts/ask.py (terminal) and the chat Lambda (Phase 6), so both
answer the same way. The network parts come in as plain functions:

    search(query) -> list of Retrieve results       (Knowledge Base)
    complete(system, user_message, max_tokens) -> text   (any model)

so this module stays testable without AWS or a model.

Steps (Phase 5 audit, 9 of 10 right):
  1. search with the student's own words
  2. ask the model to rewrite the question into the words B-CU pages use (and pull out
     any facts the student states about themselves, see memory.py), search again
  3. merge both result lists by taking turns
  4. send what we know about the student + the recent chat + the numbered sources
     + today's date + the question to the model (ADR 0005)
  5. keep only the sources the answer actually cites
"""

import re
from dataclasses import dataclass, field
from typing import Callable
from wildcatpath_core.memory import memory_for_prompt, parse_rewrite
from wildcatpath_core.answer import (
    Source,
    context_block,
    merge_results,
    sources_from_results,
)
from wildcatpath_core.prompts import (
    REWRITE_PROMPT,
    SYSTEM_PROMPT,
    build_rewrite_message,
    build_user_message,
)

MERGED_RESULTS = 8  # chunks sent to the model after merging both searches
MAX_ANSWER_TOKENS = 800  # always set: unset reserves the model's maximum
MAX_REWRITE_TOKENS = 300
MAX_QUESTION_CHARS = 500  # longer questions are cut; keeps cost and abuse in check
HISTORY_MESSAGES = 6  # recent messages the answer step sees (ADR 0005)
REWRITE_HISTORY_MESSAGES = 2  # ...and the rewrite step, to resolve "what about spring?"
HISTORY_MESSAGE_CHARS = 500  # long earlier answers are shortened
NO_SOURCES_ANSWER = (
    "I couldn't find anything about that in B-CU's public pages. "
    "Try asking another way, or contact the office that handles it."
)

Search = Callable[[str], list[dict]]
Complete = Callable[[str, str, int], str]


@dataclass
class ChatAnswer:
    answer: str
    sources: list[Source] = field(default_factory=list)  # only the cited ones
    keywords: str = ""  # what the rewrite step searched for
    facts: dict = field(default_factory=dict)  # what the student said about themselves (memory.py)


def clean_question(question: str) -> str:
    """Trim spaces and cut very long questions."""
    return " ".join(question.split())[:MAX_QUESTION_CHARS]


def rewrite_keywords(question: str, complete: Complete, earlier: str = "") -> tuple[str, dict]:
    """Search keywords and the student's facts, from one model call (see memory.py)."""
    reply = complete(REWRITE_PROMPT, build_rewrite_message(question, earlier), MAX_REWRITE_TOKENS)
    return parse_rewrite(reply)


def cited_numbers(answer: str) -> set[int]:
    """Source numbers used in the answer: "[1]", "[2][3]" and "[1, 4]" all count."""
    numbers: set[int] = set()
    for group in re.findall(r"\[([\d,\s]+)\]", answer):
        numbers.update(int(n) for n in re.findall(r"\d+", group))
    return numbers


def history_text(messages: list[dict]) -> str:
    """Earlier messages as "Student: ..." / "WildcatPath: ..." lines, long ones shortened."""
    lines = []
    for message in messages:
        who = "Student" if message["role"] == "student" else "WildcatPath"
        text = " ".join(message["text"].split())
        if len(text) > HISTORY_MESSAGE_CHARS:
            text = text[:HISTORY_MESSAGE_CHARS - 1] + "…"
        lines.append(f"{who}: {text}")
    return "\n".join(lines)


def answer_question(question: str, *, search: Search, complete: Complete, today: str,
                    rewrite: bool = True, memory: dict | None = None,
                    history: list[dict] = ()) -> ChatAnswer:
    """memory: what the student told us before (memory.py). history: this chat's
    earlier messages, oldest first, as {"role": "student"|"wildcatpath", "text": ...}."""
    question = clean_question(question)
    history = list(history)[-HISTORY_MESSAGES:]
    results = search(question)
    keywords, facts = "", {}
    if rewrite:
        earlier = history_text(history[-REWRITE_HISTORY_MESSAGES:])
        keywords, facts = rewrite_keywords(question, complete, earlier)
        if keywords:
            results = merge_results(results, search(keywords), limit=MERGED_RESULTS)

    sources = sources_from_results(results)
    if not sources:
        return ChatAnswer(answer=NO_SOURCES_ANSWER, keywords=keywords, facts=facts)

    user_message = build_user_message(
        question,
        context_block(sources),
        today=today,
        student=memory_for_prompt(memory or {}),
        conversation=history_text(history),
    )
    answer = complete(SYSTEM_PROMPT, user_message, MAX_ANSWER_TOKENS).strip()
    cited = cited_numbers(answer)
    return ChatAnswer(
        answer=answer,
        sources=[s for s in sources if s.number in cited],
        keywords=keywords,
        facts=facts,
    )