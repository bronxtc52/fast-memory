# Spec — Layer 2: Knowledge (curated world facts)

**Purpose:** hold what is *generally true* — the facts every user's answer draws on —
separately from any single user, and look them up **by exact key**.

## Rules

- **Read-only at runtime.** Knowledge is authored/curated out-of-band and shipped
  with the app (files) or seeded into a table. The bot reads it; it doesn't mutate it.
- **Keyed by a stable id/code.** A slug, a standard code (e.g. an industry
  identifier), an enum. Lookup is exact — `dict[key]`, `WHERE code = ?`.
- **Small and hand-audited.** If a human can review the whole set, you get
  correctness that RAG can't cheaply match. Keep it that way as long as you can.
- **Shaped into a prompt fragment on demand.** Don't dump the whole corpus into the
  prompt; select the few entries the user's state references and render just those.

## Shape (toy example)

`reference/knowledge/catalog.json` — a map of `id -> entry`:

```json
{
  "focus-01": {
    "id": "focus-01",
    "title": "Deep Focus Timer",
    "tags": ["productivity", "focus"],
    "blurb": "A pomodoro-style timer with distraction blocking.",
    "caveats": ["not a medical device; no health claims"]
  }
}
```

Real systems usually have **two flavors of knowledge**:

1. **Catalog-like** — the things you recommend/describe (products, articles, tools).
2. **Reference-like** — the rules you evaluate against (thresholds, policies,
   normal ranges). These often live in SQL and drive the deterministic status in the
   synthesis step.

## Retrieval helpers

Provide small functions, not a search engine:

- `by_key(key)` — one entry.
- `related(keys)` — merge entries referenced by a list of the user's state keys,
  de-duplicated.
- `prompt_context(keys)` — render those into a compact text block (plus any caveats).

## Guardrails

- **Whitelist, don't invent.** Tell the LLM to use *only* entries from the catalog and
  never fabricate ones. A short "here is the full list; if it's not here, say so"
  rule prevents plausible-sounding hallucinations.
- **Attach caveats.** If an entry carries interpretation warnings, surface them into
  the prompt so the model can't drop them.
- **Post-check the output.** After generation, verify any referenced key actually
  exists in the catalog; strip or flag ones that don't.

## When to add vector-RAG

Only when a genuine part of your knowledge is **large, unstructured, and
fast-changing** (a docs corpus, a support KB). Then add a vector store *behind the
same `prompt_context()` interface* — the synthesis step shouldn't care whether an
entry came from a dict or an embedding search.
