# Architecture

## The one idea

A chatbot needs two very different kinds of "knowing", and most memory bugs come
from mixing them:

- **Memory** — *what I know about this user.* Personal, stateful, grows over time,
  read **and** written. Lives in a SQL database, one record set per user.
- **Knowledge** — *what is generally true.* Shared, curated, read-only, changes
  rarely. Lives in small files/tables, looked up by exact key.

The LLM is neither. It is the function that, given both, produces a good answer.

## Request flow

```
                 ┌───────────────────────────────────────────┐
  user asks ───► │  1. load user MEMORY  (SQL, by user id)     │
                 │  2. build STATE snapshot + stable_hash()    │
                 │                                             │
                 │  3. cache check:                            │
                 │       hash == stored input_hash ?           │
                 │         yes ─────────────► return cached ✔  │  (no LLM call = "fast")
                 │         no  ▼                               │
                 │  4. look up KNOWLEDGE by the state's keys    │
                 │  5. compute STATUS deterministically (code)  │
                 │  6. assemble prompt = knowledge + memory +   │
                 │       question  (static prefix is cache_control)
                 │  7. call LLM  (may tool-call for detail)     │
                 │  8. store output + input_hash in SQL         │
                 └───────────────────────────────────────────┘
                                     │
                                     ▼
                       answer (LLM phrased the facts;
                       it did not decide the status)
```

## Layer 1 — memory (stateful)

Tables (see `schema/001_init.sql`):

- `user_profile` — stable attributes of the person.
- `user_fact` — the growing record: events, measurements, uploads, past choices —
  whatever your domain accumulates. Each row is a fact with a normalized key.
- `conversation_message` — dialogue history (role, content, ts).
- `generated_output` — **cache** of expensive LLM results, one logical output per
  user, carrying `input_hash` for staleness checks.
- `llm_usage` — token/cost accounting per call.

The **snapshot** (`reference/snapshot.py`) folds the parts of memory that matter for
a given generation into one immutable object with two methods: `stable_hash()`
(for cache validation) and `prompt_block()` (the text handed to the LLM).

## Layer 2 — knowledge (curated, read-only)

A small, hand-audited set of facts keyed by a stable id. In this repo it's
`reference/knowledge/catalog.json`. In a real system it might also be a few SQL
tables (reference ranges, policies). The only rule: **lookup is by exact key/code**,
merged and shaped into a prompt fragment on demand.

## Synthesis

`reference/assemble.py`:

1. Pulls the knowledge entries referenced by the user's state keys.
2. Computes any **status / eligibility deterministically** (thresholds, matching) —
   this is code, never the model.
3. Builds `system` (static: rules + catalog slice, marked for prompt caching) and
   `user` (dynamic: the user's snapshot + question).

`reference/client.py` calls the LLM with:

- **Prompt caching** on the static prefix — repeated calls read the cached prefix at
  a fraction of the input price.
- Optional **tool-use** so the model can fetch a full detail record on demand instead
  of stuffing every detail into the prompt.
- Optional **structured output** (a tool schema) when you need machine-parseable JSON
  rather than free text.

## Why not vector-RAG?

Vector RAG shines when the corpus is **large, unstructured, and fast-changing** and
you must retrieve "by meaning". This pattern targets the opposite: a **bounded,
structured, slowly-changing** domain where facts have stable keys/codes.

| | Exact lookup (this pattern) | Vector RAG |
|---|---|---|
| Best for | small curated, keyed facts | large unstructured corpus |
| Retrieval | by id/code — exact | by embedding similarity — fuzzy |
| Failure mode | "key not found" (obvious) | wrong-but-plausible chunk (silent) |
| Cost | a dict lookup | embed + ANN index + storage |
| Trust | high (deterministic) | needs guardrails |

They are **not exclusive**: a mature system uses exact lookup for the bounded parts
and vector RAG for a genuinely large corpus — both sitting behind the knowledge
layer's interface, both merged into the prompt the same way.
