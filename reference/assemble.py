"""fast-memory :: synthesis — knowledge lookup, deterministic status, prompt build.

Remember the division of labor: CODE decides, the MODEL narrates. All status /
eligibility logic is here, not in the LLM.
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

from .snapshot import State

_KNOWLEDGE = Path(__file__).parent / "knowledge" / "catalog.json"


# ------------------------------------------------------- knowledge (layer 2)
@lru_cache(maxsize=1)
def catalog() -> dict[str, dict]:
    """Curated, read-only world facts, keyed by stable id. Exact lookup, no vectors."""
    return json.loads(_KNOWLEDGE.read_text(encoding="utf-8"))


def by_key(key: str) -> dict | None:
    return catalog().get(key)


def prompt_context(keys: list[str]) -> str:
    """Render only the catalog entries the user's state references (+ caveats)."""
    seen: dict[str, dict] = {}
    for k in keys:
        entry = by_key(k)
        if entry:
            seen[entry["id"]] = entry
    if not seen:
        return ""
    lines = ["=== Relevant knowledge ==="]
    for e in seen.values():
        lines.append(f"- {e['id']}: {e['title']} — {e.get('blurb','')}")
        for c in e.get("caveats", []):
            lines.append(f"    caveat: {c}")
    return "\n".join(lines)


def slim_catalog() -> str:
    """One compact line per entry — the STATIC prefix for prompt caching."""
    return "\n".join(f"- {e['id']}: {e['title']} ({', '.join(e.get('tags', []))})"
                     for e in catalog().values())


# -------------------------------------------- deterministic status (in CODE)
def compute_status(key: str, value_num: float | None) -> str:
    """Domain rule lives HERE, never in the LLM. Toy example: a numeric threshold.

    Replace with your real thresholds / eligibility / matching. The LLM will only
    phrase the result, never decide it.
    """
    if value_num is None:
        return "none"
    if value_num >= 80:
        return "good"
    if value_num >= 60:
        return "warn"
    return "high"


# ------------------------------------------------------------ prompt assembly
GUARDRAILS = (
    "You recommend ONLY items from the catalog below. Never invent items. "
    "Do not decide status/eligibility yourself — those are given to you as facts; "
    "only explain and phrase them. Keep caveats intact."
)


def build_messages(state: State, question: str) -> tuple[str, str]:
    """Return (system, user).

    system  = STATIC (rules + slim catalog) — mark this for prompt caching.
    user    = DYNAMIC (user snapshot + relevant knowledge + question).
    """
    system = f"{GUARDRAILS}\n\n=== Catalog ===\n{slim_catalog()}"

    knowledge = prompt_context(state.keys())
    user = "\n\n".join(part for part in [
        state.prompt_block(),
        knowledge,
        f"Question: {question}",
    ] if part)

    return system, user
