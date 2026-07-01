"""fast-memory :: LLM client — prompt caching + optional tool-use / structured output.

Provider-agnostic in spirit; shown with the Anthropic Messages API. Swap for your
provider — the pattern (cacheable static prefix, dynamic suffix, tool for detail
fetch) is what matters.
"""
from __future__ import annotations

import os

# pip install anthropic
from anthropic import Anthropic

from .assemble import by_key, build_messages
from .snapshot import State

_MODEL = os.environ.get("LLM_MODEL", "claude-opus-4-8")
_client = Anthropic(api_key=os.environ.get("LLM_API_KEY"))


# A tool so the model can fetch a FULL detail record by key on demand, instead of
# stuffing every detail into the prompt.
_TOOLS = [{
    "name": "get_item",
    "description": "Fetch the full catalog record for a given item id.",
    "input_schema": {
        "type": "object",
        "properties": {"id": {"type": "string"}},
        "required": ["id"],
    },
}]


def answer(state: State, question: str) -> tuple[dict, str]:
    """Generate an answer. Returns (payload, model) to fit repo.get_or_generate()."""
    system, user = build_messages(state, question)

    messages = [{"role": "user", "content": user}]

    # STATIC system prefix marked cacheable → repeated calls read it at ~0.1x price.
    system_blocks = [{
        "type": "text",
        "text": system,
        "cache_control": {"type": "ephemeral"},
    }]

    for _ in range(3):  # tool loop, bounded
        resp = _client.messages.create(
            model=_MODEL,
            max_tokens=1024,
            system=system_blocks,
            tools=_TOOLS,
            messages=messages,
        )
        if resp.stop_reason != "tool_use":
            text = "".join(b.text for b in resp.content if b.type == "text")
            return {"text": text}, _MODEL

        # Resolve tool calls deterministically from the knowledge layer.
        messages.append({"role": "assistant", "content": resp.content})
        results = []
        for block in resp.content:
            if block.type == "tool_use" and block.name == "get_item":
                item = by_key(block.input.get("id", "")) or {"error": "not found"}
                results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": str(item),
                })
        messages.append({"role": "user", "content": results})

    # Fallback if the model kept tool-calling: one final no-tools pass.
    resp = _client.messages.create(
        model=_MODEL, max_tokens=1024, system=system_blocks, messages=messages,
    )
    text = "".join(b.text for b in resp.content if b.type == "text")
    return {"text": text}, _MODEL
