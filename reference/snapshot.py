"""fast-memory :: the State snapshot — the heart of the pattern.

An immutable fold of the user's memory that produces BOTH:
  - stable_hash()  -> deterministic hash used to skip the LLM on a cache hit
  - prompt_block() -> the exact text handed to the LLM

Because one object is the source of both, the cache can never go stale silently:
anything that would change the answer also changes the hash.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass


@dataclass(frozen=True)
class FactState:
    key: str
    value: str            # rendered value (already normalized/formatted)
    unit: str | None
    status: str | None    # good | warn | high | none — computed by CODE upstream


@dataclass(frozen=True)
class State:
    """Everything about the user that affects a given generation. Nothing more."""
    external_id: str
    display_name: str | None
    locale: str
    profile: tuple[tuple[str, str], ...]   # sorted (key, value) pairs from attributes
    facts: tuple[FactState, ...]           # sorted by key

    # ------------------------------------------------------------------ hash
    def stable_hash(self) -> str:
        """Deterministic across processes: canonical JSON, sorted keys.

        Do NOT feed timestamps, dict iteration order, or floats with variable
        formatting into this — that would churn the cache. Include exactly the
        fields that change the output.
        """
        canonical = {
            "profile": list(self.profile),
            "facts": [
                {"key": f.key, "value": f.value, "unit": f.unit, "status": f.status}
                for f in self.facts
            ],
            "locale": self.locale,
        }
        blob = json.dumps(canonical, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
        return hashlib.sha256(blob.encode("utf-8")).hexdigest()

    # ---------------------------------------------------------------- prompt
    def prompt_block(self) -> str:
        """Render the state into the text block the LLM sees."""
        lines: list[str] = []
        if self.display_name:
            lines.append(f"User: {self.display_name}")
        if self.profile:
            lines.append("Profile:")
            lines += [f"  - {k}: {v}" for k, v in self.profile]
        if self.facts:
            lines.append("Known facts:")
            for f in self.facts:
                tail = f" [{f.status}]" if f.status else ""
                unit = f" {f.unit}" if f.unit else ""
                lines.append(f"  - {f.key}: {f.value}{unit}{tail}")
        return "\n".join(lines)

    def keys(self) -> list[str]:
        """Knowledge-lookup keys implied by this state (drives prompt_context)."""
        return [f.key for f in self.facts]

    def flagged_keys(self) -> list[str]:
        """Keys whose status needs attention — often the ones worth recommending on."""
        return [f.key for f in self.facts if f.status in ("warn", "high")]


def build_state(profile_row, fact_rows) -> State:
    """Fold DB rows into an immutable, canonically-ordered snapshot."""
    profile_pairs = tuple(sorted((str(k), str(v)) for k, v in (profile_row.attributes or {}).items()))
    facts = tuple(
        sorted(
            (
                FactState(
                    key=r.key,
                    value=(f"{r.value_num:g}" if r.value_num is not None else (r.value_text or "")),
                    unit=r.unit,
                    status=r.status,
                )
                for r in fact_rows
            ),
            key=lambda f: f.key,
        )
    )
    return State(
        external_id=profile_row.external_id,
        display_name=profile_row.display_name,
        locale=profile_row.locale or "en",
        profile=profile_pairs,
        facts=facts,
    )
