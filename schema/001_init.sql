-- fast-memory :: memory layer schema (Postgres dialect)
-- Portable: adapt types for SQLite/MySQL as needed.
-- This is LAYER 1 only (per-user state). Knowledge (layer 2) is curated files,
-- not part of the DB by default.

-- ---------------------------------------------------------------------------
-- The person. Stable-ish attributes.
-- ---------------------------------------------------------------------------
CREATE TABLE user_profile (
    id            BIGSERIAL PRIMARY KEY,
    external_id   TEXT UNIQUE NOT NULL,          -- e.g. telegram/user id from your channel
    display_name  TEXT,
    locale        TEXT DEFAULT 'en',
    attributes    JSONB NOT NULL DEFAULT '{}',   -- flexible profile bag (age, prefs, ...)
    created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- The growing record: one row per remembered fact about the user.
-- (measurements, uploads, events, past choices — domain-specific.)
-- `key` is normalized so the same concept always looks the same.
-- ---------------------------------------------------------------------------
CREATE TABLE user_fact (
    id           BIGSERIAL PRIMARY KEY,
    user_id      BIGINT NOT NULL REFERENCES user_profile(id) ON DELETE CASCADE,
    key          TEXT NOT NULL,                  -- normalized concept key / code
    value_num    DOUBLE PRECISION,               -- numeric value if applicable
    value_text   TEXT,                           -- raw / textual value
    unit         TEXT,
    status       TEXT,                           -- computed by CODE, cached here (good/warn/...)
    source       TEXT,                           -- how it entered (quiz/upload/inferred)
    observed_at  TIMESTAMPTZ,                    -- when the fact is about
    created_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_user_fact_user_key ON user_fact(user_id, key);

-- ---------------------------------------------------------------------------
-- Dialogue history.
-- ---------------------------------------------------------------------------
CREATE TABLE conversation_message (
    id          BIGSERIAL PRIMARY KEY,
    user_id     BIGINT NOT NULL REFERENCES user_profile(id) ON DELETE CASCADE,
    role        TEXT NOT NULL CHECK (role IN ('user','assistant','system')),
    content     TEXT NOT NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_conv_user_time ON conversation_message(user_id, created_at);

-- ---------------------------------------------------------------------------
-- Cache of expensive LLM generations. One logical output per (user, kind).
-- `input_hash` is stable_hash(state) at generation time — used to skip the LLM
-- when the user's state hasn't changed. THIS is the "fast" in fast-memory.
-- ---------------------------------------------------------------------------
CREATE TABLE generated_output (
    id          BIGSERIAL PRIMARY KEY,
    user_id     BIGINT NOT NULL REFERENCES user_profile(id) ON DELETE CASCADE,
    kind        TEXT NOT NULL,                   -- 'portrait' | 'recommendation' | ...
    payload     JSONB NOT NULL,                  -- the generated content (text or structured)
    model       TEXT,
    input_hash  TEXT NOT NULL,                   -- stable_hash(state) when produced
    created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (user_id, kind)
);

-- ---------------------------------------------------------------------------
-- Cost / usage accounting per LLM call (optional but recommended).
-- ---------------------------------------------------------------------------
CREATE TABLE llm_usage (
    id                   BIGSERIAL PRIMARY KEY,
    user_id              BIGINT REFERENCES user_profile(id) ON DELETE SET NULL,
    surface              TEXT,                    -- 'chat' | 'portrait' | ...
    model                TEXT,
    input_tokens         INTEGER,
    output_tokens        INTEGER,
    cache_read_tokens    INTEGER,
    cache_write_tokens   INTEGER,
    latency_ms           INTEGER,
    estimated_cost_usd   NUMERIC(10,6),
    created_at           TIMESTAMPTZ NOT NULL DEFAULT now()
);
