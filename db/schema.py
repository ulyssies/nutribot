"""
Supabase client for the fitness bot.

Before first use, run this DDL in the Supabase SQL editor
(Dashboard → SQL Editor → New query):

    CREATE TABLE IF NOT EXISTS users (
        user_id             BIGINT  PRIMARY KEY,
        username            TEXT,
        daily_calorie_goal  INTEGER DEFAULT 2000,
        daily_protein_goal  INTEGER DEFAULT 150,
        weight_goal         REAL,
        created_at          TIMESTAMPTZ DEFAULT NOW()
    );

    CREATE TABLE IF NOT EXISTS meals (
        id          BIGSERIAL PRIMARY KEY,
        user_id     BIGINT  NOT NULL REFERENCES users(user_id),
        food_name   TEXT    NOT NULL,
        calories    INTEGER NOT NULL,
        protein     REAL    DEFAULT 0,
        carbs       REAL    DEFAULT 0,
        fat         REAL    DEFAULT 0,
        photo_url   TEXT,
        confirmed   BOOLEAN DEFAULT TRUE,
        logged_at   TIMESTAMPTZ DEFAULT NOW()
    );

    CREATE TABLE IF NOT EXISTS weight_logs (
        id          BIGSERIAL PRIMARY KEY,
        user_id     BIGINT  NOT NULL REFERENCES users(user_id),
        weight_kg   REAL    NOT NULL,
        logged_at   TIMESTAMPTZ DEFAULT NOW()
    );

    CREATE TABLE IF NOT EXISTS user_reminders (
        id        BIGSERIAL PRIMARY KEY,
        user_id   BIGINT  NOT NULL REFERENCES users(user_id),
        slot      TEXT    NOT NULL,
        enabled   BOOLEAN DEFAULT TRUE,
        UNIQUE(user_id, slot)
    );

Use the service_role key (not anon) as SUPABASE_KEY so the bot bypasses
Row Level Security. Never expose this key in logs or messages.
"""
from __future__ import annotations

import os

from supabase import Client, create_client

_client: Client | None = None


def get_client() -> Client:
    """Return a singleton Supabase client. Raises RuntimeError on missing env vars."""
    global _client
    if _client is None:
        url = os.environ.get("SUPABASE_URL", "")
        key = os.environ.get("SUPABASE_KEY", "")
        if not url or not key:
            raise RuntimeError(
                "SUPABASE_URL and SUPABASE_KEY must be set. "
                "Copy .env.example → .env and fill in both values."
            )
        _client = create_client(url, key)
    return _client


def initialize_db() -> None:
    """Verify Supabase connectivity on startup. Raises if the DB is unreachable."""
    get_client().table("users").select("user_id").limit(1).execute()
