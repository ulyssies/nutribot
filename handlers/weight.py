from __future__ import annotations

import logging

from telegram import Update
from telegram.ext import (
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from db.queries import ensure_user, get_latest_weight, get_previous_weight, log_weight

logger = logging.getLogger(__name__)

AWAITING_WEIGHT = 0


async def weight_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = update.message.from_user
    ensure_user(user.id, user.username or user.first_name)

    # Allow inline: /weight 75.5
    if context.args:
        parsed = _parse_weight(context.args[0])
        if parsed is not None:
            await _save_and_confirm(update, parsed)
            return ConversationHandler.END
        await update.message.reply_text(
            "Couldn't read that weight. Please enter a number in lbs (e.g., `165`).",
            parse_mode="Markdown",
        )
        return AWAITING_WEIGHT

    await update.message.reply_text(
        "⚖️ What's your current weight in lbs? _(e.g., `165`)_",
        parse_mode="Markdown",
    )
    return AWAITING_WEIGHT


async def receive_weight(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    parsed = _parse_weight(update.message.text.strip())

    if parsed is None:
        await update.message.reply_text(
            "Please enter a number in lbs (e.g., `165`).",
            parse_mode="Markdown",
        )
        return AWAITING_WEIGHT

    await _save_and_confirm(update, parsed)
    return ConversationHandler.END


def _parse_weight(text: str) -> float | None:
    try:
        return float(text.replace(",", "."))
    except ValueError:
        return None


async def _save_and_confirm(update: Update, weight_kg: float) -> None:
    user_id = update.message.from_user.id
    log_weight(user_id, weight_kg)

    trend_text = ""
    previous = get_previous_weight(user_id)
    if previous:
        diff = weight_kg - previous["weight_kg"]
        if diff < -0.05:
            trend_text = f" _(↓ {abs(diff):.1f} lbs since last log)_"
        elif diff > 0.05:
            trend_text = f" _(↑ {diff:.1f} lbs since last log)_"
        else:
            trend_text = " _(no change since last log)_"

    await update.message.reply_text(
        f"⚖️ Weight logged: *{weight_kg} lbs*{trend_text}",
        parse_mode="Markdown",
    )


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("Weight logging cancelled.")
    return ConversationHandler.END


weight_handler = ConversationHandler(
    entry_points=[CommandHandler("weight", weight_command)],
    states={
        AWAITING_WEIGHT: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_weight)],
    },
    fallbacks=[CommandHandler("cancel", cancel)],
)
