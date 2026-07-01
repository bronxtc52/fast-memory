# Spec — Synthesis: combining memory + knowledge at answer time

This is where the two layers meet the LLM. The order matters.

## Steps

1. **Load & snapshot memory.** Build the immutable `State` from the user's rows.
2. **Cache check.** If `stable_hash(state) == stored input_hash` for this output
   kind, return the cached payload. Done — no LLM call.
3. **Look up knowledge.** From the state's keys, pull the relevant catalog/reference
   entries (`prompt_context(keys)`).
4. **Compute status deterministically.** Thresholds, eligibility, matching — in
   **code**. Write results onto the state / facts. The LLM must not redo this.
5. **Assemble the prompt:**
   - `system` (STATIC): rules + guardrails + a compact slice of the catalog. Mark
     this prefix with **prompt caching** — it's identical across users/turns.
   - `user` (DYNAMIC): `state.prompt_block()` + the knowledge fragment + the question.
6. **Call the LLM.** Optionally expose a **tool** so it can fetch a full detail
   record by key instead of pre-loading everything. Optionally force **structured
   output** via a tool schema when you need JSON.
7. **Post-process.** Validate referenced keys against the catalog; apply any
   substance/keyword fallback linking; sanitize output for the channel.
8. **Persist.** Save the result to `generated_output` with `input_hash`, and log
   `llm_usage`.

## The division of labor (memorize this)

> **Code decides. The model narrates.**

- Deciding *whether* a value is normal/abnormal, *whether* a user is eligible,
  *which* rule applies → **code**.
- Turning those decided facts into a fluent, helpful, personalized answer → **LLM**.

This split is what makes the system trustworthy in high-stakes domains: the model
can be wrong about phrasing, but it is never the authority on the facts.

## Prompt caching

Put everything stable (rules, catalog slice) at the **front** of the prompt and mark
it cacheable. Repeated calls read that prefix at a fraction of the input price. Put
the per-user, per-turn content **after** it. Order = static-then-dynamic.

## Structured output vs free text

- **Free text** for conversational replies.
- **Structured output** (a tool/JSON schema) when the result drives UI — cards,
  action lists, dashboards. Coerce/validate the JSON before trusting it (strip unknown
  keys, clamp lengths, resolve ids).
