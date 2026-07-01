# AGENTS.md — read this first

You are an AI agent asked to deploy or adapt **fast-memory** for a project. This
file tells you what the pattern *is*, the invariants you must not break, and the
exact steps to stand it up. Read `ARCHITECTURE.md` and `spec/` for detail.

## What this is, in one paragraph

fast-memory is a two-layer memory pattern for LLM chatbots. **Layer 1 (memory)** is
per-user state that grows over time, stored in a normal SQL database. **Layer 2
(knowledge)** is a small, curated, read-only set of world facts looked up by exact
key (not by vector similarity). At answer time you assemble a prompt =
`knowledge + user memory + the question` and call the LLM. The LLM stores nothing;
it only combines. Any derived *status* (good/bad, normal/abnormal, eligible/not) is
computed by **your code**, not the model — the model only phrases it. Expensive
generations are cached and regenerated **only when a hash of the user's state
changes**.

## Invariants — do not break these

1. **Memory ≠ knowledge.** Never store world facts as prompt string constants, and
   never store per-user data in the knowledge files. They have different lifecycles
   (memory = read/write, per user; knowledge = read-only, shared).
2. **The LLM is not a datastore.** It does not "remember" between calls. Everything
   it needs is passed in the prompt each time, pulled from the two layers.
3. **Code decides, the model narrates.** Classification/thresholding/eligibility is
   deterministic code (`assemble.py`). The LLM formulates the answer around those
   facts. This is the anti-hallucination guard — critical in any domain where a made-up
   claim is harmful.
4. **Cache on a state hash.** Store `input_hash = stable_hash(state)` next to every
   cached generation. On a new request, if the hash matches, return the cache and do
   **not** call the LLM. See `reference/snapshot.py`.
5. **Exact lookup before vectors.** For a bounded, structured, slowly-changing corpus,
   use dict/key/code lookup. Only reach for a vector DB if the corpus is large,
   unstructured, and fast-changing — and if so, it belongs in the knowledge layer,
   behind the same interface.

## Deploy checklist

- [ ] Provision Postgres (or adapt the DDL to your engine).
- [ ] Apply `schema/001_init.sql`.
- [ ] Copy `.env.example` → `.env`; set `DATABASE_URL` and `LLM_API_KEY`.
- [ ] Install deps (`pip install -r reference/requirements.txt`).
- [ ] Replace `reference/knowledge/catalog.json` with your curated facts, keyed by a
      stable id. Keep it small and hand-audited.
- [ ] Edit `reference/snapshot.py::State` to hold exactly the fields your bot must
      remember. Everything in `State` feeds `stable_hash()` and the prompt.
- [ ] Edit `reference/assemble.py` so the deterministic status/eligibility logic
      matches your domain. The LLM must not recompute these.
- [ ] Run `examples/walkthrough.md` and confirm: first call generates, second
      identical call is a cache hit (no LLM call).

## Adapt, don't fork blindly

The toy domain here is "a personal recommendation assistant" (remembers a user's
stated preferences, recommends items from a small catalog). Map it to yours:

| Toy concept | Your concept (examples) |
|---|---|
| `user_profile` | account, persona, settings |
| `user_fact` | measurements, events, uploaded data, past choices |
| `catalog.json` (knowledge) | products, policies, reference ranges, docs index |
| deterministic status in `assemble.py` | thresholds, eligibility, matching rules |
| `generated_output` cache | portrait, summary, dashboard, recommendation |

If you preserve the five invariants above, you have the same system.
