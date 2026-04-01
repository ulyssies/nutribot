"""
Nutritionist persona — answers free-text questions using Claude API
with full user fitness context injected into the system prompt.
"""
from __future__ import annotations

import logging
import os

import anthropic
from telegram import Update
from telegram.ext import ContextTypes, MessageHandler, filters

from db.queries import ensure_user, get_nutritionist_context

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """\
You are a knowledgeable, encouraging nutritionist. You have access to the user's fitness data shown below. \
Give specific, data-driven answers based on their actual numbers. Be direct and practical, not generic. \
Never give medical advice but do give real nutritional guidance. Keep responses concise — \
this is a Telegram chat. Use markdown where it helps readability.

{context}"""


def _build_context_string(ctx: dict) -> str:
    user       = ctx["user"] or {}
    cal_goal   = user.get("daily_calorie_goal", 2000)
    prot_goal  = user.get("daily_protein_goal", 150)
    wt_goal    = user.get("weight_goal")

    lw         = ctx["latest_weight"]
    cur_weight = lw["weight_kg"] if lw else None

    avg_cals   = ctx["avg_daily_calories"]
    avg_prot   = ctx["avg_daily_protein"]
    today      = ctx["today_macros"]

    # Deficit/surplus estimate (rough TDEE = weight × 15 for moderate activity)
    tdee_est   = int(cur_weight * 15) if cur_weight else cal_goal + 500
    deficit    = tdee_est - avg_cals if avg_cals > 0 else 0

    # Timeline calculation
    timeline = ""
    if cur_weight and wt_goal and avg_cals > 0:
        lbs_diff = cur_weight - wt_goal
        if lbs_diff > 0.5 and deficit > 0:
            weeks      = (lbs_diff * 3500) / (deficit * 7)
            wk_low, wk_high = max(1, round(weeks * 0.9)), round(weeks * 1.1)
            timeline   = (
                f"\nEstimated timeline to goal: {wk_low}–{wk_high} weeks "
                f"at current avg deficit of ~{deficit:.0f} cal/day"
            )
        elif lbs_diff < -0.5 and deficit < 0:
            weeks      = (abs(lbs_diff) * 3500) / (abs(deficit) * 7)
            wk_low, wk_high = max(1, round(weeks * 0.9)), round(weeks * 1.1)
            timeline   = (
                f"\nEstimated timeline to goal: {wk_low}–{wk_high} weeks "
                f"at current avg surplus of ~{abs(deficit):.0f} cal/day"
            )

    meals_text = "\n".join(
        f"  - {m['food_name']}: {m['calories']} cal, {m['protein']:.0f}g protein"
        for m in ctx["recent_meals"][:10]
    ) or "  None logged yet"

    return (
        f"Current weight: {f'{cur_weight} lbs' if cur_weight else 'not logged'}\n"
        f"Goal weight: {f'{wt_goal} lbs' if wt_goal else 'not set'}\n"
        f"Daily calorie goal: {cal_goal} cal\n"
        f"Daily protein goal: {prot_goal}g\n"
        f"7-day avg calories: {avg_cals} cal/day\n"
        f"7-day avg protein: {avg_prot}g/day\n"
        f"Estimated TDEE: ~{tdee_est} cal/day\n"
        f"Estimated daily {'deficit' if deficit > 0 else 'surplus'}: ~{abs(deficit):.0f} cal/day"
        f"{timeline}\n"
        f"Today so far: {today['calories']} cal, {today['protein']:.0f}g protein, "
        f"{today['carbs']:.0f}g carbs, {today['fat']:.0f}g fat\n\n"
        f"Recent meals (last 10 logged):\n{meals_text}"
    )


async def nutritionist_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.message.from_user
    ensure_user(user.id, user.username or user.first_name)

    thinking = await update.message.reply_text("💭 Thinking…")

    try:
        ctx        = get_nutritionist_context(user.id)
        ctx_string = _build_context_string(ctx)
        question   = update.message.text

        client  = anthropic.AsyncAnthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
        message = await client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=1024,
            system=SYSTEM_PROMPT.format(context=ctx_string),
            messages=[{"role": "user", "content": question}],
        )
        answer = message.content[0].text
    except Exception as exc:
        logger.error("Nutritionist API error for user %s: %s", user.id, exc)
        await thinking.delete()
        await update.message.reply_text(
            "Sorry, I couldn't process that right now. Try again in a moment."
        )
        return

    await thinking.delete()
    try:
        await update.message.reply_text(answer, parse_mode="Markdown")
    except Exception:
        # Markdown parse error — send plain
        await update.message.reply_text(answer)


# Registered last in bot.py so ConversationHandlers take priority
nutritionist_message_handler = MessageHandler(
    filters.TEXT & ~filters.COMMAND,
    nutritionist_handler,
)
