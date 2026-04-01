from __future__ import annotations

import logging
import math

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from db.queries import ensure_user, get_latest_weight, get_user, set_calorie_goal, set_goals

logger = logging.getLogger(__name__)

# Conversation states
AWAITING_WEIGHT_GOAL = 0
AWAITING_ACTIVITY = 1
AWAITING_CONFIRMATION = 2
AWAITING_CUSTOM_CALORIES = 3

# Rough TDEE multiplier per lb of bodyweight by activity level.
# These estimates (cal per lb) are intentionally conservative so users
# see a real deficit/surplus rather than an inflated maintenance number.
ACTIVITY_MULTIPLIERS = {
    "sedentary": 13,   # desk job, little/no exercise
    "light":     15,   # light exercise 1–3 days/week
    "moderate":  17,   # moderate exercise 3–5 days/week
    "active":    19,   # hard exercise 6–7 days/week
}

ACTIVITY_LABELS = {
    "sedentary": "🪑 Sedentary (desk job, little exercise)",
    "light":     "🚶 Lightly active (1–3 days/week)",
    "moderate":  "🏃 Moderately active (3–5 days/week)",
    "active":    "💪 Very active (6–7 days/week)",
}


def _calculate_goals(
    current_weight: float,
    goal_weight: float,
    activity: str,
) -> tuple[int, int]:
    """
    Return (daily_calories, daily_protein_g) based on current weight,
    goal weight, and activity level.

    Calorie logic:
      - Losing: TDEE - 500 (~1 lb/week deficit)
      - Gaining: TDEE + 300 (~0.5 lb/week surplus, slower to limit fat gain)
      - Maintaining: TDEE

    Protein logic:
      - Losing: 1.0 g/lb of goal weight (high protein preserves muscle in a deficit)
      - Gaining/maintaining: 0.8 g/lb of current weight
    """
    multiplier = ACTIVITY_MULTIPLIERS[activity]
    tdee = current_weight * multiplier

    if goal_weight < current_weight - 1:
        calories = round(tdee - 500)
        protein = math.ceil(goal_weight * 1.0)
    elif goal_weight > current_weight + 1:
        calories = round(tdee + 300)
        protein = math.ceil(current_weight * 0.8)
    else:
        calories = round(tdee)
        protein = math.ceil(current_weight * 0.8)

    return max(calories, 1200), protein  # floor at 1200 for safety


# ---------------------------------------------------------------------------
# Handler functions
# ---------------------------------------------------------------------------

async def setgoal_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = update.message.from_user
    ensure_user(user.id, user.username or user.first_name)

    latest = get_latest_weight(user.id)
    user_data = get_user(user.id)

    if latest:
        current_weight = latest["weight_kg"]  # stored in lbs (column name is legacy)
        context.user_data["current_weight"] = current_weight
        weight_line = f"Current weight: *{current_weight} lbs*\n"
    else:
        weight_line = "_No weight logged yet — log your weight with /weight first for auto-calculations._\n"

    current_cal = user_data["daily_calorie_goal"] if user_data else 2000
    current_prot = user_data.get("daily_protein_goal", 150) if user_data else 150
    current_wt_goal = user_data["weight_goal"] if user_data else None

    goals_line = f"Current goals: *{current_cal} cal/day*, *{current_prot}g protein/day*"
    if current_wt_goal:
        goals_line += f", target *{current_wt_goal} lbs*"

    await update.message.reply_text(
        f"{weight_line}{goals_line}\n\n"
        "What's your goal weight in lbs?",
        parse_mode="Markdown",
    )
    return AWAITING_WEIGHT_GOAL


async def receive_weight_goal(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    try:
        goal_weight = float(update.message.text.strip().replace(",", "."))
    except ValueError:
        await update.message.reply_text("Please enter a number in lbs (e.g., `160`).", parse_mode="Markdown")
        return AWAITING_WEIGHT_GOAL

    context.user_data["goal_weight"] = goal_weight

    # If we have their current weight, proceed to activity level.
    # If not, skip the auto-calculation and just save the goal.
    if "current_weight" not in context.user_data:
        set_calorie_goal(update.message.from_user.id, 2000)
        from db.queries import set_weight_goal
        set_weight_goal(update.message.from_user.id, goal_weight)
        await update.message.reply_text(
            f"✅ Goal weight set to *{goal_weight} lbs*.\n\n"
            "Log your weight with /weight so I can calculate personalised calorie and protein targets next time.",
            parse_mode="Markdown",
        )
        return ConversationHandler.END

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton(ACTIVITY_LABELS["sedentary"], callback_data="activity_sedentary")],
        [InlineKeyboardButton(ACTIVITY_LABELS["light"],     callback_data="activity_light")],
        [InlineKeyboardButton(ACTIVITY_LABELS["moderate"],  callback_data="activity_moderate")],
        [InlineKeyboardButton(ACTIVITY_LABELS["active"],    callback_data="activity_active")],
    ])
    await update.message.reply_text(
        "What's your activity level?",
        reply_markup=keyboard,
    )
    return AWAITING_ACTIVITY


async def receive_activity(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    activity = query.data.replace("activity_", "")
    current_weight = context.user_data["current_weight"]
    goal_weight = context.user_data["goal_weight"]

    calories, protein = _calculate_goals(current_weight, goal_weight, activity)
    context.user_data["suggested_calories"] = calories
    context.user_data["suggested_protein"] = protein
    context.user_data["goal_weight"] = goal_weight

    if goal_weight < current_weight - 1:
        direction = f"lose weight ({current_weight:.0f} → {goal_weight:.0f} lbs)"
    elif goal_weight > current_weight + 1:
        direction = f"gain weight ({current_weight:.0f} → {goal_weight:.0f} lbs)"
    else:
        direction = "maintain your current weight"

    keyboard = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ Use these", callback_data="confirm_use")],
        [InlineKeyboardButton("✏️ Set custom calories", callback_data="confirm_custom")],
    ])
    await query.edit_message_text(
        f"To *{direction}* at a *{ACTIVITY_LABELS[activity].split('(')[0].strip()}* activity level:\n\n"
        f"🔥 Daily calories: *{calories} cal*\n"
        f"🥩 Daily protein: *{protein}g*\n\n"
        "_(Protein is kept high to preserve muscle. Calorie estimate is based on your bodyweight — "
        "adjust after a few weeks of tracking if needed.)_",
        reply_markup=keyboard,
        parse_mode="Markdown",
    )
    return AWAITING_CONFIRMATION


async def receive_confirmation(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    if query.data == "confirm_use":
        user_id = query.from_user.id
        calories = context.user_data["suggested_calories"]
        protein = context.user_data["suggested_protein"]
        goal_weight = context.user_data["goal_weight"]
        set_goals(user_id, calories, protein, goal_weight)
        await query.edit_message_text(
            f"✅ Goals saved!\n\n"
            f"🔥 *{calories} cal/day*\n"
            f"🥩 *{protein}g protein/day*\n"
            f"⚖️ Target weight: *{goal_weight} lbs*",
            parse_mode="Markdown",
        )
        return ConversationHandler.END

    # confirm_custom — ask for a calorie number
    await query.edit_message_text(
        f"What daily calorie goal would you like? _(suggested: {context.user_data['suggested_calories']})_",
        parse_mode="Markdown",
    )
    return AWAITING_CUSTOM_CALORIES


async def receive_custom_calories(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    digits = "".join(filter(str.isdigit, update.message.text.strip()))
    if not digits:
        await update.message.reply_text("Please enter a number (e.g., `1800`).", parse_mode="Markdown")
        return AWAITING_CUSTOM_CALORIES

    calories = int(digits)
    protein = context.user_data["suggested_protein"]
    goal_weight = context.user_data["goal_weight"]
    set_goals(update.message.from_user.id, calories, protein, goal_weight)

    await update.message.reply_text(
        f"✅ Goals saved!\n\n"
        f"🔥 *{calories} cal/day*\n"
        f"🥩 *{protein}g protein/day*\n"
        f"⚖️ Target weight: *{goal_weight} lbs*",
        parse_mode="Markdown",
    )
    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data.clear()
    await update.message.reply_text("Goal setting cancelled.")
    return ConversationHandler.END


goals_handler = ConversationHandler(
    entry_points=[CommandHandler("setgoal", setgoal_command)],
    per_message=False,
    states={
        AWAITING_WEIGHT_GOAL: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, receive_weight_goal)
        ],
        AWAITING_ACTIVITY: [
            CallbackQueryHandler(receive_activity, pattern="^activity_")
        ],
        AWAITING_CONFIRMATION: [
            CallbackQueryHandler(receive_confirmation, pattern="^confirm_")
        ],
        AWAITING_CUSTOM_CALORIES: [
            MessageHandler(filters.TEXT & ~filters.COMMAND, receive_custom_calories)
        ],
    },
    fallbacks=[CommandHandler("cancel", cancel)],
)
