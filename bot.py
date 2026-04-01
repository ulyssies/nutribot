"""
Entry point. Initialises the database, registers all handlers, sets up
scheduled jobs, and starts polling Telegram.
"""
import logging
import os

from dotenv import load_dotenv
from telegram import Update
from telegram.ext import (
    Application,
    ApplicationHandlerStop,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from db.queries import is_user_allowed
from db.schema import initialize_db
from handlers.goals import goals_handler
from handlers.log_manual import log_manual_handler
from handlers.meal import photo_meal_handler
from handlers.nutritionist import nutritionist_message_handler
from handlers.reminders import reminder_toggle_handler, reminders_handler
from handlers.report import report_handler, stats_handler
from handlers.weight import weight_handler
from scheduler.jobs import setup_jobs

load_dotenv()

logging.basicConfig(
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)


async def _whitelist_gate(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Block non-whitelisted users before any handler runs (group -1)."""
    user = update.effective_user
    if user is None or is_user_allowed(user.id):
        return
    if update.callback_query:
        await update.callback_query.answer("This bot is private.", show_alert=True)
    else:
        await update.effective_message.reply_text(
            "This bot is private. Contact the owner to request access."
        )
    raise ApplicationHandlerStop


async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    from db.queries import ensure_user
    user = update.message.from_user
    ensure_user(user.id, user.username or user.first_name)
    await update.message.reply_text(
        "👋 *Welcome to your Fitness Tracker!*\n\n"
        "📸 *Log a meal* — just send a photo of your food\n\n"
        "Commands:\n"
        "⚖️ /weight — Log your weight\n"
        "📊 /stats — Today's calories & protein\n"
        "📈 /report — Weekly progress with charts\n"
        "🎯 /setgoal — Set calorie/protein/weight goals\n"
        "✏️ /log — Manual calorie entry\n"
        "⏰ /reminders — Configure daily nudges\n\n"
        "💬 _Ask me anything — nutrition, goals, what to eat tonight_",
        parse_mode="Markdown",
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "🏋️ *Fitness Tracker — Commands*\n\n"
        "📸 Send any photo — AI estimates calories & macros\n"
        "💬 Ask anything — your personal nutritionist will answer\n\n"
        "/stats — Today's calories & protein vs goals\n"
        "/report — Full weekly progress with charts\n"
        "/weight — Log your weight (e.g. `/weight 165`)\n"
        "/setgoal — Set calorie, protein & weight goals\n"
        "/log — Manual calorie entry (no photo)\n"
        "/reminders — Toggle noon & evening nudges\n"
        "/cancel — Cancel current conversation",
        parse_mode="Markdown",
    )


def main() -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN not set. Copy .env.example → .env.")

    initialize_db()
    logger.info("Database initialised.")

    app = Application.builder().token(token).build()

    # Whitelist gate — runs before all other handlers (group -1)
    # Raises ApplicationHandlerStop for unknown users, preventing any group-0 handler from firing
    app.add_handler(MessageHandler(filters.ALL, _whitelist_gate), group=-1)
    app.add_handler(CallbackQueryHandler(_whitelist_gate), group=-1)

    # Core
    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help",  help_command))

    # ConversationHandlers first — they capture state-specific messages
    app.add_handler(photo_meal_handler)    # entry: PHOTO
    app.add_handler(log_manual_handler)    # entry: /log
    app.add_handler(weight_handler)
    app.add_handler(goals_handler)

    # Simple command handlers
    app.add_handler(report_handler)
    app.add_handler(stats_handler)
    app.add_handler(reminders_handler)
    app.add_handler(reminder_toggle_handler)

    # Nutritionist — catch-all for free text; must be LAST
    app.add_handler(nutritionist_message_handler)

    setup_jobs(app.job_queue)

    logger.info("Bot is running. Press Ctrl+C to stop.")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
