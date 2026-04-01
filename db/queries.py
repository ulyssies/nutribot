"""
All database queries live here. No direct DB calls anywhere else in the codebase.
"""
from __future__ import annotations

import datetime
import os
from zoneinfo import ZoneInfo

from db.schema import get_client

_EASTERN = ZoneInfo("America/New_York")
_DAY_RESET_HOUR = 3  # new day starts at 3 AM Eastern


# ---------------------------------------------------------------------------
# Date helpers — logical day runs 03:00 Eastern to 03:00 Eastern next day
# ---------------------------------------------------------------------------

def _logical_today() -> datetime.date:
    """
    Return the 'logical' date for logging.
    Before 3 AM US/Eastern we're still on the previous calendar day,
    so a late-night log counts toward the day that just ended.
    """
    now = datetime.datetime.now(_EASTERN)
    if now.hour < _DAY_RESET_HOUR:
        return (now - datetime.timedelta(days=1)).date()
    return now.date()


def _logical_day_bounds(date: datetime.date) -> tuple[str, str]:
    """Return (start_iso, end_iso) bounding a logical day as UTC-aware ISO strings.

    The logical day runs from 03:00 Eastern on `date` to 03:00 Eastern the next day.
    """
    start = datetime.datetime(date.year, date.month, date.day, _DAY_RESET_HOUR, 0, 0, tzinfo=_EASTERN)
    end = start + datetime.timedelta(days=1)
    return start.isoformat(), end.isoformat()


def _logical_date_of(ts_str: str) -> str:
    """Map a Supabase TIMESTAMPTZ string to its logical date (YYYY-MM-DD)."""
    dt = datetime.datetime.fromisoformat(ts_str).astimezone(_EASTERN)
    if dt.hour < _DAY_RESET_HOUR:
        return (dt - datetime.timedelta(days=1)).date().isoformat()
    return dt.date().isoformat()


# ---------------------------------------------------------------------------
# Access control
# ---------------------------------------------------------------------------

def _get_allowed_users() -> set[int]:
    """Load allowed Telegram user IDs from ALLOWED_USER_IDS env var.

    Returns an empty set when the var is unset — callers treat empty as 'allow all'
    (useful during local development; always set this in production).
    """
    raw = os.environ.get("ALLOWED_USER_IDS", "")
    if not raw.strip():
        return set()
    return {int(uid.strip()) for uid in raw.split(",") if uid.strip()}


def is_user_allowed(user_id: int) -> bool:
    """Return True if the user is on the whitelist, or if no whitelist is configured."""
    allowed = _get_allowed_users()
    return not allowed or user_id in allowed


# ---------------------------------------------------------------------------
# Users
# ---------------------------------------------------------------------------

def ensure_user(user_id: int, username: str) -> None:
    """Register user on first contact; update username if it changed.
    Silently no-ops for users not on the whitelist — the pre-handler in
    bot.py already sent them a rejection message.
    """
    if not is_user_allowed(user_id):
        return

    client = get_client()
    client.table("users").upsert(
        {"user_id": user_id, "username": username},
        on_conflict="user_id",
    ).execute()

    # Seed default reminders — ignore_duplicates preserves the user's toggle state
    for slot in ("noon", "evening"):
        client.table("user_reminders").upsert(
            {"user_id": user_id, "slot": slot, "enabled": True},
            on_conflict="user_id,slot",
            ignore_duplicates=True,
        ).execute()


def get_user(user_id: int) -> dict | None:
    result = get_client().table("users").select("*").eq("user_id", user_id).execute()
    return result.data[0] if result.data else None


def get_all_users() -> list[dict]:
    return get_client().table("users").select("*").execute().data


def set_calorie_goal(user_id: int, goal: int) -> None:
    get_client().table("users").update({"daily_calorie_goal": goal}).eq("user_id", user_id).execute()


def set_weight_goal(user_id: int, goal: float) -> None:
    get_client().table("users").update({"weight_goal": goal}).eq("user_id", user_id).execute()


def set_goals(user_id: int, calorie_goal: int, protein_goal: int, weight_goal: float) -> None:
    """Set calorie, protein, and weight goals in one write."""
    get_client().table("users").update({
        "daily_calorie_goal": calorie_goal,
        "daily_protein_goal": protein_goal,
        "weight_goal":        weight_goal,
    }).eq("user_id", user_id).execute()


def set_protein_goal(user_id: int, goal: int) -> None:
    get_client().table("users").update({"daily_protein_goal": goal}).eq("user_id", user_id).execute()


# ---------------------------------------------------------------------------
# Meals
# ---------------------------------------------------------------------------

def insert_meal(user_id: int, meal_data: dict) -> None:
    """
    Insert a confirmed meal entry.

    meal_data keys: meal_description, calories, protein, carbs, fat,
                    photo_file_id (optional), confirmed (optional, default True)
    """
    get_client().table("meals").insert({
        "user_id":   user_id,
        "food_name": meal_data["meal_description"],
        "calories":  int(meal_data["calories"]),
        "protein":   float(meal_data.get("protein", 0)),
        "carbs":     float(meal_data.get("carbs", 0)),
        "fat":       float(meal_data.get("fat", 0)),
        "photo_url": meal_data.get("photo_file_id"),
        "confirmed": bool(meal_data.get("confirmed", True)),
    }).execute()


def get_meals_today(user_id: int) -> list[dict]:
    """Return all meal entries for today, most recent first."""
    today = _logical_today()
    start, end = _logical_day_bounds(today)
    rows = (
        get_client()
        .table("meals")
        .select("food_name,calories,protein,carbs,fat,logged_at")
        .eq("user_id", user_id)
        .gte("logged_at", start)
        .lt("logged_at", end)
        .order("logged_at", desc=True)
        .execute()
        .data
    )
    return [{**r, "meal_description": r["food_name"]} for r in rows]


def has_logged_today(user_id: int) -> bool:
    """Return True if the user has at least one confirmed meal entry today."""
    today = _logical_today()
    start, end = _logical_day_bounds(today)
    result = (
        get_client()
        .table("meals")
        .select("id")
        .eq("user_id", user_id)
        .eq("confirmed", True)
        .gte("logged_at", start)
        .lt("logged_at", end)
        .limit(1)
        .execute()
    )
    return len(result.data) > 0


def get_todays_macros(user_id: int) -> dict:
    """Return summed calories, protein, carbs, and fat for today's confirmed meals."""
    today = _logical_today()
    start, end = _logical_day_bounds(today)
    rows = (
        get_client()
        .table("meals")
        .select("calories,protein,carbs,fat")
        .eq("user_id", user_id)
        .eq("confirmed", True)
        .gte("logged_at", start)
        .lt("logged_at", end)
        .execute()
        .data
    )
    return {
        "calories": sum(int(r["calories"]) for r in rows),
        "protein":  sum(float(r["protein"]) for r in rows),
        "carbs":    sum(float(r["carbs"]) for r in rows),
        "fat":      sum(float(r["fat"]) for r in rows),
    }


def get_todays_calories(user_id: int) -> int:
    return get_todays_macros(user_id)["calories"]


def get_weekly_calories(user_id: int) -> list[dict]:
    """Return a list of 7 dicts (oldest first) with daily calorie totals. Zero-fills missing days."""
    today = _logical_today()
    days = [(today - datetime.timedelta(days=i)).isoformat() for i in range(6, -1, -1)]
    start, _ = _logical_day_bounds(today - datetime.timedelta(days=6))
    _, end    = _logical_day_bounds(today)

    rows = (
        get_client()
        .table("meals")
        .select("calories,logged_at")
        .eq("user_id", user_id)
        .eq("confirmed", True)
        .gte("logged_at", start)
        .lt("logged_at", end)
        .execute()
        .data
    )
    by_date: dict[str, int] = {}
    for r in rows:
        d = _logical_date_of(r["logged_at"])
        by_date[d] = by_date.get(d, 0) + int(r["calories"])

    return [{"date": d, "calories": by_date.get(d, 0)} for d in days]


def get_weekly_protein(user_id: int) -> list[dict]:
    """Return a list of 7 dicts (oldest first) with daily protein totals. Zero-fills missing days."""
    today = _logical_today()
    days = [(today - datetime.timedelta(days=i)).isoformat() for i in range(6, -1, -1)]
    start, _ = _logical_day_bounds(today - datetime.timedelta(days=6))
    _, end    = _logical_day_bounds(today)

    rows = (
        get_client()
        .table("meals")
        .select("protein,logged_at")
        .eq("user_id", user_id)
        .eq("confirmed", True)
        .gte("logged_at", start)
        .lt("logged_at", end)
        .execute()
        .data
    )
    by_date: dict[str, float] = {}
    for r in rows:
        d = _logical_date_of(r["logged_at"])
        by_date[d] = by_date.get(d, 0.0) + float(r["protein"])

    return [{"date": d, "protein": by_date.get(d, 0)} for d in days]


def get_nutritionist_context(user_id: int) -> dict:
    """Pull all stats needed to give the nutritionist full context about the user."""
    user        = get_user(user_id)
    weekly_cals = get_weekly_calories(user_id)
    weekly_prot = get_weekly_protein(user_id)
    latest_wt   = get_latest_weight(user_id)
    today_mac   = get_todays_macros(user_id)
    recent      = get_recent_meals(user_id, limit=14)

    days_with_cals = [d for d in weekly_cals if d["calories"] > 0]
    days_with_prot = [d for d in weekly_prot if d["protein"]  > 0]

    avg_calories = (
        sum(d["calories"] for d in days_with_cals) / len(days_with_cals)
        if days_with_cals else 0
    )
    avg_protein = (
        sum(d["protein"] for d in days_with_prot) / len(days_with_prot)
        if days_with_prot else 0
    )

    return {
        "user":               user,
        "latest_weight":      latest_wt,
        "today_macros":       today_mac,
        "weekly_calories":    weekly_cals,
        "weekly_protein":     weekly_prot,
        "avg_daily_calories": round(avg_calories),
        "avg_daily_protein":  round(avg_protein),
        "recent_meals":       recent,
    }


def get_recent_meals(user_id: int, limit: int = 5) -> list[dict]:
    return (
        get_client()
        .table("meals")
        .select("food_name,calories,protein,carbs,fat,logged_at")
        .eq("user_id", user_id)
        .eq("confirmed", True)
        .order("logged_at", desc=True)
        .limit(limit)
        .execute()
        .data
    )


# ---------------------------------------------------------------------------
# Weight
# ---------------------------------------------------------------------------

def log_weight(user_id: int, weight_kg: float) -> None:
    get_client().table("weight_logs").insert({"user_id": user_id, "weight_kg": weight_kg}).execute()


def get_latest_weight(user_id: int) -> dict | None:
    result = (
        get_client()
        .table("weight_logs")
        .select("weight_kg,logged_at")
        .eq("user_id", user_id)
        .order("logged_at", desc=True)
        .limit(1)
        .execute()
    )
    if not result.data:
        return None
    r = result.data[0]
    return {"weight_kg": r["weight_kg"], "date": r["logged_at"][:10]}


def get_previous_weight(user_id: int) -> dict | None:
    """Second-most-recent entry — used to compute trend in weight handler."""
    result = (
        get_client()
        .table("weight_logs")
        .select("weight_kg,logged_at")
        .eq("user_id", user_id)
        .order("logged_at", desc=True)
        .limit(2)
        .execute()
    )
    if len(result.data) < 2:
        return None
    r = result.data[1]
    return {"weight_kg": r["weight_kg"], "date": r["logged_at"][:10]}


def get_weight_logs(user_id: int, days: int = 30) -> list[dict]:
    cutoff = (datetime.date.today() - datetime.timedelta(days=days)).isoformat()
    rows = (
        get_client()
        .table("weight_logs")
        .select("weight_kg,logged_at")
        .eq("user_id", user_id)
        .gte("logged_at", cutoff)
        .order("logged_at")
        .execute()
        .data
    )
    return [{"date": r["logged_at"][:10], "weight_kg": r["weight_kg"]} for r in rows]


# ---------------------------------------------------------------------------
# Reminders
# ---------------------------------------------------------------------------

def get_user_reminders(user_id: int) -> dict:
    """Return {'noon': bool, 'evening': bool} for the user."""
    rows = (
        get_client()
        .table("user_reminders")
        .select("slot,enabled")
        .eq("user_id", user_id)
        .execute()
        .data
    )
    result = {"noon": True, "evening": True}
    for r in rows:
        result[r["slot"]] = r["enabled"]
    return result


def toggle_reminder(user_id: int, slot: str) -> bool:
    """Flip enabled state for the given slot. Returns the new state."""
    current = (
        get_client()
        .table("user_reminders")
        .select("enabled")
        .eq("user_id", user_id)
        .eq("slot", slot)
        .execute()
    )
    new_state = not current.data[0]["enabled"] if current.data else True
    get_client().table("user_reminders").upsert(
        {"user_id": user_id, "slot": slot, "enabled": new_state},
        on_conflict="user_id,slot",
    ).execute()
    return new_state


def get_users_with_reminder_enabled(slot: str) -> list[dict]:
    """Return all users who have the given reminder slot enabled."""
    reminder_rows = (
        get_client()
        .table("user_reminders")
        .select("user_id")
        .eq("slot", slot)
        .eq("enabled", True)
        .execute()
        .data
    )
    if not reminder_rows:
        return []
    user_ids = [r["user_id"] for r in reminder_rows]
    return (
        get_client()
        .table("users")
        .select("user_id,username")
        .in_("user_id", user_ids)
        .execute()
        .data
    )
