from __future__ import annotations

import logging

from telegram import Update
from telegram.ext import CommandHandler, ContextTypes

from db.queries import (
    ensure_user,
    get_latest_weight,
    get_recent_meals,
    get_todays_calories,
    get_todays_macros,
    get_user,
    get_weekly_calories,
    get_weekly_protein,
    get_weight_logs,
)
from graphs.charts import (
    generate_calorie_chart,
    generate_daily_stats_chart,
    generate_protein_chart,
    generate_weight_chart,
)

logger = logging.getLogger(__name__)


async def report_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.message.from_user
    ensure_user(user.id, user.username or user.first_name)
    user_id = user.id

    user_data    = get_user(user_id)
    calorie_goal = user_data["daily_calorie_goal"]            if user_data else 2000
    protein_goal = user_data.get("daily_protein_goal", 150)   if user_data else 150
    weight_goal  = user_data["weight_goal"]                   if user_data else None

    today_macros  = get_todays_macros(user_id)
    weekly_cals   = get_weekly_calories(user_id)
    weekly_prot   = get_weekly_protein(user_id)
    latest_weight = get_latest_weight(user_id)
    recent_meals  = get_recent_meals(user_id, limit=5)

    # ---- Aggregates ----
    days_with_cals  = [d for d in weekly_cals if d["calories"] > 0]
    days_with_prot  = [d for d in weekly_prot if d["protein"]  > 0]

    weekly_avg_cal  = (
        sum(d["calories"] for d in days_with_cals) / len(days_with_cals)
        if days_with_cals else 0
    )
    weekly_avg_prot = (
        sum(d["protein"] for d in days_with_prot) / len(days_with_prot)
        if days_with_prot else 0
    )
    best_prot_day   = max(weekly_prot, key=lambda d: d["protein"], default=None)
    days_hit_prot   = sum(1 for d in weekly_prot if d["protein"] >= protein_goal)

    # ---- Today's status ----
    cal_eaten  = today_macros["calories"]
    prot_eaten = today_macros["protein"]
    cal_rem    = calorie_goal - cal_eaten
    prot_rem   = protein_goal - prot_eaten

    def _status(eaten, goal, unit):
        diff = goal - eaten
        if diff > 0:
            return f"*{eaten}{unit}* / {goal}{unit} _({diff}{unit} remaining)_"
        return f"*{eaten}{unit}* / {goal}{unit} _({abs(diff)}{unit} over goal)_"

    lines = [
        "📊 *Weekly Report*\n",
        f"🔥 Today's calories: {_status(cal_eaten, calorie_goal, '')} cal",
        f"🥩 Today's protein:  {_status(prot_eaten, protein_goal, 'g')}",
        f"\n*7-day averages:*",
        f"  Calories: *{weekly_avg_cal:.0f} cal/day*",
        f"  Protein:  *{weekly_avg_prot:.0f}g/day* "
        f"_(hit goal {days_hit_prot}/7 days)_",
    ]

    if best_prot_day and best_prot_day["protein"] > 0:
        import datetime
        d = datetime.datetime.strptime(best_prot_day["date"], "%Y-%m-%d")
        lines.append(
            f"  Best protein day: *{d.strftime('%A')}* "
            f"({best_prot_day['protein']:.0f}g)"
        )

    if latest_weight:
        wt_line = f"\n⚖️ *Latest weight:* {latest_weight['weight_kg']} lbs"
        if weight_goal:
            diff = latest_weight["weight_kg"] - weight_goal
            if diff > 0.05:
                wt_line += f" _({diff:.1f} lbs to goal)_"
            elif diff < -0.05:
                wt_line += " _(goal surpassed 🎉)_"
            else:
                wt_line += " _(goal reached! 🎉)_"
        lines.append(wt_line)
    else:
        lines.append("\n_No weight logged yet — use /weight to start tracking._")

    if recent_meals:
        lines.append("\n*Recent meals:*")
        for meal in recent_meals:
            lines.append(
                f"  • {meal['food_name']} — {meal['calories']} cal"
                + (f", {meal['protein']:.0f}g protein" if meal.get("protein") else "")
            )

    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")

    # ---- Charts ----
    if any(d["calories"] > 0 for d in weekly_cals):
        buf, insight = generate_calorie_chart(weekly_cals, calorie_goal)
        await update.message.reply_photo(photo=buf, caption=f"📊 {insight}")

    if any(d["protein"] > 0 for d in weekly_prot):
        buf, insight = generate_protein_chart(weekly_prot, protein_goal)
        await update.message.reply_photo(photo=buf, caption=f"🥩 {insight}")

    weight_data = get_weight_logs(user_id, days=30)
    if len(weight_data) >= 2:
        buf, insight = generate_weight_chart(weight_data)
        await update.message.reply_photo(photo=buf, caption=f"⚖️ {insight}")


async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.message.from_user
    ensure_user(user.id, user.username or user.first_name)
    user_id = user.id

    user_data  = get_user(user_id)
    cal_goal   = user_data["daily_calorie_goal"]           if user_data else 2000
    prot_goal  = user_data.get("daily_protein_goal", 150)  if user_data else 150

    macros      = get_todays_macros(user_id)
    cal_eaten   = macros["calories"]
    prot_eaten  = macros["protein"]
    carbs_eaten = macros["carbs"]
    fat_eaten   = macros["fat"]

    def _status(eaten, goal, unit):
        diff = goal - eaten
        if diff > 0:
            return f"*{eaten}{unit}* / {goal}{unit} _({diff}{unit} remaining)_"
        return f"*{eaten}{unit}* / {goal}{unit} _({abs(diff)}{unit} over goal)_"

    lines = [
        "📊 *Today's Stats*\n",
        f"🔥 Calories: {_status(cal_eaten, cal_goal, '')} cal",
        f"🥩 Protein:  {_status(prot_eaten, prot_goal, 'g')}",
        f"🍞 Carbs:    *{carbs_eaten:.0f}g* logged today",
        f"🧈 Fat:      *{fat_eaten:.0f}g* logged today",
    ]

    cal_rem  = cal_goal  - cal_eaten
    prot_rem = prot_goal - prot_eaten
    if cal_rem > 0 or prot_rem > 0:
        parts = []
        if cal_rem  > 0: parts.append(f"*{cal_rem} cal*")
        if prot_rem > 0: parts.append(f"*{prot_rem}g protein*")
        lines.append(f"\n_You still need {' and '.join(parts)} to hit your goals today._")
    else:
        lines.append("\n_You've hit all your goals for today! 🎉_")

    await update.message.reply_text("\n".join(lines), parse_mode="Markdown")

    if cal_eaten > 0 or prot_eaten > 0:
        buf = generate_daily_stats_chart(
            macros={"calories": cal_eaten, "protein": prot_eaten},
            goals={"calories": cal_goal,  "protein": prot_goal},
        )
        await update.message.reply_photo(photo=buf)


report_handler = CommandHandler("report", report_command)
stats_handler  = CommandHandler("stats",  stats_command)
