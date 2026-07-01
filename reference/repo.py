"""fast-memory :: repository — read/write ops for the memory layer.

Note the cache discipline in get_or_generate(): the LLM is only called when the
state hash differs from the stored one.
"""
from __future__ import annotations

from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import GeneratedOutput, UserFact, UserProfile
from .snapshot import State, build_state


# ------------------------------------------------------------------ profile
def get_or_create_user(db: Session, external_id: str, **defaults) -> UserProfile:
    user = db.scalar(select(UserProfile).where(UserProfile.external_id == external_id))
    if user is None:
        user = UserProfile(external_id=external_id, **defaults)
        db.add(user)
        db.flush()
    return user


# -------------------------------------------------------------------- facts
def save_fact(db: Session, user_id: int, key: str, *, value_num=None, value_text=None,
              unit=None, status=None, source=None) -> UserFact:
    fact = UserFact(
        user_id=user_id, key=key, value_num=value_num, value_text=value_text,
        unit=unit, status=status, source=source,
    )
    db.add(fact)
    db.flush()
    return fact


def load_state(db: Session, user: UserProfile) -> State:
    facts = db.scalars(select(UserFact).where(UserFact.user_id == user.id)).all()
    return build_state(user, facts)


# ----------------------------------------------------------- cached outputs
def get_output(db: Session, user_id: int, kind: str) -> GeneratedOutput | None:
    return db.scalar(
        select(GeneratedOutput).where(
            GeneratedOutput.user_id == user_id, GeneratedOutput.kind == kind
        )
    )


def upsert_output(db: Session, user_id: int, kind: str, payload: dict,
                  model: str, input_hash: str) -> GeneratedOutput:
    row = get_output(db, user_id, kind)
    if row is None:
        row = GeneratedOutput(user_id=user_id, kind=kind)
        db.add(row)
    row.payload = payload
    row.model = model
    row.input_hash = input_hash
    db.flush()
    return row


def get_or_generate(
    db: Session,
    user: UserProfile,
    kind: str,
    state: State,
    generate: Callable[[State], tuple[dict, str]],
) -> tuple[dict, bool]:
    """Return (payload, was_cached).

    THE core cache discipline: if the stored output was produced from the same
    state hash, return it and DO NOT call the LLM. Otherwise generate, store, return.
    """
    current_hash = state.stable_hash()
    existing = get_output(db, user.id, kind)
    if existing is not None and existing.input_hash == current_hash:
        return existing.payload, True

    payload, model = generate(state)          # <-- the expensive LLM call happens here
    upsert_output(db, user.id, kind, payload, model, current_hash)
    return payload, False
