"""Network adapters for chat.py: the Knowledge Base search and the model call.

Unlike the rest of wildcatpath_core, this module talks to the network. It is
kept small and separate so the logic in chat.py stays testable without it.

Model providers (the product is not tied to one model, ADR 0003):
  bedrock  Bedrock Converse API; model_id like "us.anthropic.claude-haiku-5-5"
  openai   any OpenAI-compatible API (Gemini via AI Studio, Nebius, ...);
           needs base_url and api_key
"""

import json
import urllib.request

import boto3

from wildcatpath_core.answer import search_filter

NUMBER_OF_RESULTS = 6  # chunks per search
MODEL_TIMEOUT_SECONDS = 30


def kb_search(knowledge_base_id: str, catalog_year: str | None = None):
    """A search(query) function for chat.answer_question."""
    client = boto3.client("bedrock-agent-runtime")
    config = {"numberOfResults": NUMBER_OF_RESULTS}
    query_filter = search_filter(catalog_year)
    if query_filter:
        config["filter"] = query_filter

    def search(query: str) -> list[dict]:
        response = client.retrieve(
            knowledgeBaseId=knowledge_base_id,
            retrievalQuery={"text": query},
            # A managed KB rejects vectorSearchConfiguration (ADR 0003 "Checks").
            retrievalConfiguration={"managedSearchConfiguration": config},
        )
        return response["retrievalResults"]

    return search


def bedrock_complete(model_id: str):
    """A complete(system, user_message, max_tokens) function using Bedrock Converse."""
    client = boto3.client("bedrock-runtime")

    def complete(system: str, user_message: str, max_tokens: int) -> str:
        response = client.converse(
            modelId=model_id,
            system=[{"text": system}],
            messages=[{"role": "user", "content": [{"text": user_message}]}],
            inferenceConfig={"maxTokens": max_tokens, "temperature": 0},
        )
        return response["output"]["message"]["content"][0]["text"]

    return complete


def openai_request(base_url: str, api_key: str, path: str, body: dict | None = None) -> dict:
    request = urllib.request.Request(
        base_url.rstrip("/") + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=MODEL_TIMEOUT_SECONDS) as response:
        return json.load(response)


def openai_complete(model_id: str, base_url: str, api_key: str):
    """A complete(system, user_message, max_tokens) function for OpenAI-compatible APIs."""

    def complete(system: str, user_message: str, max_tokens: int) -> str:
        response = openai_request(base_url, api_key, "/chat/completions", {
            "model": model_id,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user_message},
            ],
            "max_tokens": max_tokens,
            "temperature": 0,
        })
        return response["choices"][0]["message"]["content"] or ""

    return complete


def make_complete(provider: str, model_id: str, base_url: str = "", api_key: str = ""):
    if provider == "bedrock":
        return bedrock_complete(model_id)
    if provider == "openai":
        if not base_url or not api_key:
            raise ValueError("the openai provider needs base_url and api_key")
        return openai_complete(model_id, base_url, api_key)
    raise ValueError(f"unknown provider {provider!r}: use bedrock or openai")
