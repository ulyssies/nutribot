"""
Scheduled background jobs.
Registered via the PTB JobQueue (APScheduler under the hood).
"""
import datetime
import logging

from telegram.ext import ContextTypes, JobQueue

from db.queries import (
    get_all_users,
    get_user,
    get_users_with_reminder_enabled,
    get_weekly_calories,
    get_weekly_protein,
    get_weight_logs,
    has_logged_today,
)
from graphs.charts import generate_calorie_chart, generate_protein_chart, generate_weight_chart

logger = logging.getLogger(__name__)


async def send_weekly_graphs(context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Send weekly calorie, protein, and weight charts to every registered user.
    Runs daily; only fires on Mondays.
    """
    if datetime.date.today().weekday() != 0:
        return

    users = get_all_users()
    logger.info("Sending weekly graphs to %d users", len(users))

    for user in users:
        user_id   = user["user_id"]
        user_data = get_user(user_id) or {}
        cal_goal  = user_data.get("daily_calorie_goal", 2000)
        prot_goal = user_data.get("daily_protein_goal", 150)

        try:
            calorie_data = get_weekly_calories(user_id)
            if any(d["calories"] > 0 for d in calorie_data):
                buf, insight = generate_calorie_chart(calorie_data, cal_goal)
                await context.bot.send_photo(
                    chat_id=user_id, photo=buf,
                    caption=f"📊 {insight}",
                )

            protein_data = get_weekly_protein(user_id)
            if any(d["protein"] > 0 for d in protein_data):
                buf, insight = generate_protein_chart(protein_data, prot_goal)
                await context.bot.send_photo(
                    chat_id=user_id, photo=buf,
                    caption=f"🥩 {insight}",
                )

            weight_data = get_weight_logs(user_id, days=30)
            if len(weight_data) >= 2:
                buf, insight = generate_weight_chart(weight_data)
                await context.bot.send_photo(
                    chat_id=user_id, photo=buf,
                    caption=f"⚖️ {insight}",
                )
        except Exception:
            logger.exception("Failed to send weekly graphs to user %s", user_id)


async def _send_nudges(context: ContextTypes.DEFAULT_TYPE, slot: str) -> None:
    users = get_users_with_reminder_enabled(slot)
    logger.info("Running %s reminder check for %d users", slot, len(users))
    for user in users:
        user_id = user["user_id"]
        try:
            if not has_logged_today(user_id):
                await context.bot.send_message(
                    chat_id=user_id,
                    text="Haven't logged anything today yet 👀 send a photo of your last meal!",
                )
        except Exception:
            logger.exception("Failed to send %s nudge to user %s", slot, user_id)


async def noon_reminder(context: ContextTypes.DEFAULT_TYPE) -> None:
    await _send_nudges(context, "noon")


async def evening_reminder(context: ContextTypes.DEFAULT_TYPE) -> None:
    await _send_nudges(context, "evening")


def setup_jobs(job_queue: JobQueue) -> None:
    job_queue.run_daily(
        send_weekly_graphs,
        time=datetime.time(hour=8, minute=0, tzinfo=datetime.timezone.utc),
    )
    job_queue.run_daily(
        noon_reminder,
        time=datetime.time(hour=12, minute=0, tzinfo=datetime.timezone.utc),
    )
    job_queue.run_daily(
        evening_reminder,
        time=datetime.time(hour=19, minute=0, tzinfo=datetime.timezone.utc),
    )
    logger.info(
        "Scheduled: weekly graphs (Mon 08:00 UTC), "
        "noon nudge (12:00 UTC), evening nudge (19:00 UTC)"
    )
