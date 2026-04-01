"""
Photo-based meal logging handler.

Flow:
  1. User sends a photo → Claude Vision estimates calories/macros
  2. Bot shows estimates with Yes / Edit buttons
  3. Yes  → insert_meal and done
  4. Edit → user types corrections → insert_meal and done
"""
from __future__ import annotations

import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from db.queries import ensure_user, get_todays_calories, get_user, insert_meal
from utils.parser import analyze_meal_photo

logger = logging.getLogger(__name__)

# Conversation states
AWAITING_CONFIRMATION = 0
AWAITING_CORRECTION   = 1


def _confirmation_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("✅ Yes, log it", callback_data="meal_confirm"),
            InlineKeyboardButton("✏️ Edit",        callback_data="meal_edit"),
        ]
    ])


def _format_meal_summary(meal: dict) -> str:
    return (
        f"🍽️ *{meal['meal_description']}*\n\n"
        f"🔥 Calories: *{meal['calories']}*\n"
        f"🥩 Protein:  *{meal['protein']}g*\n"
        f"🍞 Carbs:    *{meal['carbs']}g*\n"
        f"🧈 Fat:      *{meal['fat']}g*\n\n"
        "Does this look right?"
    )


async def handle_photo(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = update.message.from_user
    ensure_user(user.id, user.username or user.first_name)

    # Grab the highest-resolution version Telegram offers
    photo = update.message.photo[-1]
    thinking = await update.message.reply_text("🔍 Analyzing your meal…")

    try:
        photo_file = await context.bot.get_file(photo.file_id)
        photo_bytes = bytes(await photo_file.download_as_bytearray())
        meal_data = await analyze_meal_photo(photo_bytes)
    except Exception as exc:
        logger.error("Vision API error for user %s: %s", user.id, exc)
        await thinking.delete()
        await update.message.reply_text(
            "Sorry, I couldn't analyze that photo. Try again or use /log to enter values manually."
        )
        return ConversationHandler.END

    # Attach the Telegram file_id so we can store it as a reference
    meal_data["photo_file_id"] = photo.file_id
    context.user_data["pending_meal"] = meal_data

    await thinking.delete()
    await update.message.reply_text(
        _format_meal_summary(meal_data),
        reply_markup=_confirmation_keyboard(),
        parse_mode="Markdown",
    )
    return AWAITING_CONFIRMATION


async def handle_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    meal_data = context.user_data.pop("pending_meal", None)
    if not meal_data:
        await query.edit_message_text("Session expired — please send the photo again.")
        return ConversationHandler.END

    user_id = query.from_user.id
    insert_meal(user_id, meal_data)

    today_total  = get_todays_calories(user_id)
    user_db      = get_user(user_id)
    goal         = user_db["daily_calorie_goal"] if user_db else 2000
    remaining    = goal - today_total
    goal_line    = (
        f"_{remaining} remaining today_"
        if remaining > 0
        else f"_{abs(remaining)} over goal today_"
    )

    await query.edit_message_text(
        f"✅ Logged!\n\n"
        f"Today's total: *{today_total} / {goal} cal* — {goal_line}",
        parse_mode="Markdown",
    )
    return ConversationHandler.END


async def handle_edit(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    meal = context.user_data.get("pending_meal", {})
    await query.edit_message_text(
        f"Current estimate:\n"
        f"`{meal.get('meal_description','?')}, "
        f"{meal.get('calories','?')} cal, "
        f"{meal.get('protein','?')}g protein, "
        f"{meal.get('carbs','?')}g carbs, "
        f"{meal.get('fat','?')}g fat`\n\n"
        "Reply with the corrected values:\n"
        "`Meal name, calories, protein, carbs, fat`\n\n"
        "Example: `Chicken caesar salad, 480, 32, 18, 28`",
        parse_mode="Markdown",
    )
    return AWAITING_CORRECTION


async def handle_correction(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = update.message.text.strip()
    pending = context.user_data.get("pending_meal", {})

    parsed = _parse_correction(text, pending)
    if parsed is None:
        await update.message.reply_text(
            "Couldn't read that. Please use the format:\n"
            "`Meal name, calories, protein, carbs, fat`\n"
            "Example: `Chicken caesar salad, 480, 32, 18, 28`",
            parse_mode="Markdown",
        )
        return AWAITING_CORRECTION

    context.user_data["pending_meal"] = parsed

    await update.message.reply_text(
        _format_meal_summary(parsed),
        reply_markup=_confirmation_keyboard(),
        parse_mode="Markdown",
    )
    return AWAITING_CONFIRMATION


def _parse_correction(text: str, current: dict) -> dict | None:
    """
    Parse a comma-separated correction string.
    Format: "description, calories, protein, carbs, fat"
    Falls back to current values for any field that can't be parsed.
    """
    parts = [p.strip() for p in text.split(",")]
    if len(parts) < 2:
        return None

    try:
        # First part is always the description if it contains non-digits
        import re
        numbers = []
        description = current.get("meal_description", "meal")

        for i, part in enumerate(parts):
            cleaned = re.sub(r"[^\d.]", "", part)
            if cleaned:
                numbers.append(float(cleaned))
            elif i == 0:
                description = part

        if not numbers:
            return None

        # Fill in from current values for any missing positions
        defaults = [
            current.get("calories", 0),
            current.get("protein", 0),
            current.get("carbs", 0),
            current.get("fat", 0),
        ]
        while len(numbers) < 4:
            numbers.append(defaults[len(numbers)])

        return {
            "meal_description": description,
            "calories":         int(numbers[0]),
            "protein":          int(numbers[1]),
            "carbs":            int(numbers[2]),
            "fat":              int(numbers[3]),
            "photo_file_id":    current.get("photo_file_id"),
        }
    except (ValueError, IndexError):
        return None


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.pop("pending_meal", None)
    await update.message.reply_text("Meal logging cancelled.")
    return ConversationHandler.END


photo_meal_handler = ConversationHandler(
    entry_points=[MessageHandler(filters.PHOTO, handle_photo)],
    states={
        AWAITING_CONFIRMATION: [
            CallbackQueryHandler(handle_confirm, pattern="^meal_confirm$"),
            CallbackQueryHandler(handle_edit,    pattern="^meal_edit$"),
        ],
        AWAITING_CORRECTION: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, handle_correction),
        ],
    },
    fallbacks=[CommandHandler("cancel", cancel)],
    per_message=False,
)
