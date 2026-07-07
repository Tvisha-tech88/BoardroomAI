"""
Supabase session storage.

Persists each completed boardroom run (idea + executive reports + CEO synthesis).
Only active when BOARDROOM_PERSISTENCE_ENABLED=true.

Table schema (apply in Supabase SQL editor):

    create table boardroom_sessions (
        id          uuid primary key default gen_random_uuid(),
        created_at  timestamptz default now(),
        title       text not null,
        idea_json   jsonb not null,
        reports_json jsonb not null,
        verdict_json jsonb not null
    );
"""

from __future__ import annotations

from boardroom.config.settings import settings


def get_supabase_client():
    """Return a Supabase client if persistence is enabled, else None."""
    if not settings.persistence_enabled:
        return None

    # TODO (Phase 7): import and initialise supabase client
    # from supabase import create_client
    # return create_client(settings.supabase_url, settings.supabase_anon_key)
    raise NotImplementedError("Supabase persistence not yet implemented")


async def save_session(
    title: str,
    idea_json: dict,
    reports_json: dict,
    verdict_json: dict,
) -> str | None:
    """
    Persist a completed boardroom session.

    Returns the session UUID, or None if persistence is disabled.
    """
    client = get_supabase_client()
    if client is None:
        return None

    # TODO (Phase 7): implement upsert
    raise NotImplementedError


async def list_sessions(limit: int = 20) -> list[dict]:
    """Return recent boardroom sessions for the history view."""
    client = get_supabase_client()
    if client is None:
        return []

    # TODO (Phase 7): implement select
    raise NotImplementedError
