# Spec — Layer 1: Memory (per-user state)

**Purpose:** remember everything the bot knows *about a specific user*, so answers
are continuous and personalized across sessions.

## Rules

- One record set per user, keyed by an `external_id` from your channel.
- Facts are **normalized on write** — the same concept always stored under the same
  `key` (so lookups and hashing are stable).
- Any derived `status` on a fact is written by **code**, not the LLM.
- Raw values are preserved; normalization/derivation is additive, never destructive.

## What lives here

| Data | Table | Notes |
|---|---|---|
| Profile | `user_profile` | stable attributes + flexible `attributes` JSONB |
| Facts / observations | `user_fact` | the growing record; one row per fact |
| Dialogue | `conversation_message` | recent turns feed the prompt |
| Cached generations | `generated_output` | carries `input_hash` for staleness |
| Cost | `llm_usage` | per-call accounting |

## The snapshot (the heart of it)

Before any generation, fold the relevant memory into one **immutable** object —
the `State` (see `reference/snapshot.py`). It has two jobs:

1. `stable_hash()` — a deterministic hash of the state's content. Compare it to the
   `input_hash` stored on a cached output; if equal, **skip the LLM entirely** and
   return the cache. This is the performance/cost win.
2. `prompt_block()` — render the state into the exact text block handed to the LLM.

Because the snapshot is the single source of both the hash and the prompt, the cache
can never go stale silently: any change that would change the answer also changes the
hash.

### stable_hash requirements

- Deterministic across processes: sort keys, fixed number formatting, stable field
  order. (Do **not** hash Python `dict`/`set` iteration order or timestamps like
  "now".)
- Include exactly the fields that affect the output — no more (or you invalidate the
  cache needlessly), no less (or you serve stale answers).

## FSM / onboarding (optional)

If you collect the user's data through a guided flow (a quiz, a wizard), model it as
an explicit state machine so partial progress survives restarts. Each completed step
writes to the memory layer; the snapshot reads from it.
