"""
/reminders command — lets users toggle their noon and evening logging nudges.
"""
from __future__ import annotations

import logging

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import CallbackQueryHandler, CommandHandler, ContextTypes

from db.queries import ensure_user, get_user_reminders, toggle_reminder

logger = logging.getLogger(__name__)


def _reminders_keyboard(reminders: dict) -> InlineKeyboardMarkup:
    noon_label    = f"🌞 Noon reminder: {'✅ ON' if reminders['noon'] else '❌ OFF'}"
    evening_label = f"🌙 Evening reminder: {'✅ ON' if reminders['evening'] else '❌ OFF'}"
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(noon_label,    callback_data="reminder_noon")],
        [InlineKeyboardButton(evening_label, callback_data="reminder_evening")],
    ])


async def reminders_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.message.from_user
    ensure_user(user.id, user.username or user.first_name)

    reminders = get_user_reminders(user.id)
    await update.message.reply_text(
        "⏰ *Reminder Settings*\n\n"
        "If you haven't logged anything by *12:00 PM* or *7:00 PM UTC*, "
        "I'll send you a nudge. Tap to toggle:\n",
        reply_markup=_reminders_keyboard(reminders),
        parse_mode="Markdown",
    )


async def reminder_toggle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()

    slot = query.data.replace("reminder_", "")
    toggle_reminder(query.from_user.id, slot)

    reminders = get_user_reminders(query.from_user.id)
    await query.edit_message_reply_markup(reply_markup=_reminders_keyboard(reminders))


reminders_handler    = CommandHandler("reminders", reminders_command)
reminder_toggle_handler = CallbackQueryHandler(reminder_toggle_callback, pattern="^reminder_")
