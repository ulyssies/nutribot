"""
/log — Manual meal entry fallback.
Primary logging method is photo-based. This handler exists for cases
where the user wants to enter values without a photo.
"""
from __future__ import annotations

import logging
import re

from telegram import Update
from telegram.ext import (
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from db.queries import ensure_user, get_todays_calories, get_user, insert_meal

logger = logging.getLogger(__name__)

AWAITING_DETAILS = 0

_INTRO = (
    "📸 Just send a photo of your meal to log it automatically.\n\n"
    "For manual entry, reply with your meal details:\n"
    "`Meal name, calories, protein, carbs, fat`\n\n"
    "Example: `Chicken and rice, 650, 45, 60, 20`\n"
    "_(protein, carbs, fat in grams — or leave them out to log calories only)_"
)


async def log_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = update.message.from_user
    ensure_user(user.id, user.username or user.first_name)

    # If they passed args inline (/log chicken, 500, 40, 50, 15), handle immediately
    if context.args:
        parsed = _parse(", ".join(context.args))
        if parsed:
            await _save_and_confirm(update, parsed)
            return ConversationHandler.END

    await update.message.reply_text(_INTRO, parse_mode="Markdown")
    return AWAITING_DETAILS


async def receive_details(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    parsed = _parse(update.message.text.strip())
    if not parsed:
        await update.message.reply_text(
            "Couldn't read that. Use the format:\n"
            "`Meal name, calories, protein, carbs, fat`\n"
            "Example: `Oatmeal, 350, 12, 60, 6`",
            parse_mode="Markdown",
        )
        return AWAITING_DETAILS

    await _save_and_confirm(update, parsed)
    return ConversationHandler.END


def _parse(text: str) -> dict | None:
    """
    Parse 'meal name, cals, protein, carbs, fat' — protein/carbs/fat optional.
    Returns a meal_data dict or None if unparseable.
    """
    parts = [p.strip() for p in text.split(",")]
    if len(parts) < 2:
        return None

    # First part is the name if it has non-digit characters
    name = ""
    numbers: list[float] = []

    for i, part in enumerate(parts):
        digits = re.sub(r"[^\d.]", "", part)
        if digits and (i > 0 or part.strip().replace(".", "").isdigit()):
            numbers.append(float(digits))
        else:
            name = part if not name else name

    if not numbers:
        return None

    defaults = [0.0, 0.0, 0.0, 0.0]  # cal, protein, carbs, fat
    for i, n in enumerate(numbers[:4]):
        defaults[i] = n

    return {
        "meal_description": name or "Manual entry",
        "calories":  int(defaults[0]),
        "protein":   int(defaults[1]),
        "carbs":     int(defaults[2]),
        "fat":       int(defaults[3]),
        "confirmed": True,
    }


async def _save_and_confirm(update: Update, meal_data: dict) -> None:
    user_id = update.message.from_user.id
    insert_meal(user_id, meal_data)

    today   = get_todays_calories(user_id)
    user_db = get_user(user_id)
    goal    = user_db["daily_calorie_goal"] if user_db else 2000
    rem     = goal - today

    goal_line = f"_{rem} remaining today_" if rem > 0 else f"_{abs(rem)} over goal_"

    await update.message.reply_text(
        f"✅ Logged *{meal_data['meal_description']}* — {meal_data['calories']} cal"
        + (f", {meal_data['protein']}g protein" if meal_data['protein'] else "")
        + f"\nToday's total: *{today} / {goal} cal* — {goal_line}",
        parse_mode="Markdown",
    )


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("Manual entry cancelled.")
    return ConversationHandler.END


log_manual_handler = ConversationHandler(
    entry_points=[CommandHandler("log", log_command)],
    states={
        AWAITING_DETAILS: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_details)],
    },
    fallbacks=[CommandHandler("cancel", cancel)],
)
