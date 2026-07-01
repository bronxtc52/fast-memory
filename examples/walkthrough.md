# Walkthrough — end to end on the toy domain

Toy domain: a **personal recommendation assistant** that remembers a user's habits
(as scored facts) and recommends items from the small catalog in
`reference/knowledge/catalog.json`.

## 0. Setup

```bash
createdb fastmemory
psql fastmemory -f schema/001_init.sql
cp .env.example .env      # set DATABASE_URL and LLM_API_KEY
pip install -r reference/requirements.txt
```

## 1. Remember something about the user (write to Layer 1)

```python
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from reference import repo
from reference.assemble import compute_status

engine = create_engine("postgresql+psycopg://localhost/fastmemory")
with Session(engine) as db:
    user = repo.get_or_create_user(db, external_id="tg:42", display_name="Sam", locale="en")

    # A fact enters memory. Its STATUS is decided by CODE, not the model.
    score = 55
    repo.save_fact(db, user.id, key="focus-01",
                   value_num=score, status=compute_status("focus-01", score),
                   source="quiz")
    db.commit()
```

## 2. Ask a question (synthesis + cache)

```python
from reference import client

with Session(engine) as db:
    user = repo.get_or_create_user(db, external_id="tg:42")
    state = repo.load_state(db, user)          # fold memory into an immutable snapshot

    payload, cached = repo.get_or_generate(
        db, user, kind="recommendation", state=state,
        generate=lambda s: client.answer(s, "What should I focus on this week?"),
    )
    db.commit()
    print("cached:", cached)                    # -> False (first time)
    print(payload["text"])                      # LLM phrased the code-decided facts
```

## 3. Ask again — cache hit, no LLM call

```python
with Session(engine) as db:
    user = repo.get_or_create_user(db, external_id="tg:42")
    state = repo.load_state(db, user)
    payload, cached = repo.get_or_generate(
        db, user, kind="recommendation", state=state,
        generate=lambda s: client.answer(s, "What should I focus on this week?"),
    )
    print("cached:", cached)                    # -> True. state hash unchanged → no LLM.
```

## 4. Change the user's state → cache invalidates automatically

```python
with Session(engine) as db:
    user = repo.get_or_create_user(db, external_id="tg:42")
    repo.save_fact(db, user.id, key="sleep-01", value_num=40,
                   status=compute_status("sleep-01", 40), source="quiz")
    db.commit()

    state = repo.load_state(db, user)           # new fact -> new stable_hash()
    payload, cached = repo.get_or_generate(
        db, user, kind="recommendation", state=state,
        generate=lambda s: client.answer(s, "What should I focus on this week?"),
    )
    print("cached:", cached)                    # -> False. hash changed → regenerated.
```

## What just happened

- **Memory** grew in SQL (`user_fact`), one normalized fact at a time.
- **Knowledge** stayed read-only (`catalog.json`), looked up by exact key.
- **Code** decided each fact's status; the **LLM** only phrased the answer.
- The **hash** of the snapshot gated the LLM: identical state → cache hit; changed
  state → regenerate. That's fast-memory.
