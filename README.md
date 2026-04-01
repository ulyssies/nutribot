<div align="center">

# 🏋️ Fitness Agent

**Telegram bot for meal photos, macros, weight, goals, dark weekly charts, and an AI nutritionist — backed by Supabase.**

[![Status](https://img.shields.io/badge/Status-Active-22c55e?style=for-the-badge)](.)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![Claude](https://img.shields.io/badge/Claude_AI-191919?style=for-the-badge&logo=anthropic&logoColor=white)](https://anthropic.com)
[![Supabase](https://img.shields.io/badge/Supabase-3ECF8E?style=for-the-badge&logo=supabase&logoColor=white)](https://supabase.com)
[![Telegram](https://img.shields.io/badge/Telegram_Bot-26A5E4?style=for-the-badge&logo=telegram&logoColor=white)](https://core.telegram.org/bots)

> **Personal tool:** Built for private fitness tracking with multi-user-ready design (whitelist + per-user data). Not a SaaS — host it yourself, plug in your keys, and invite only the Telegram accounts you trust.

</div>

---

## How it works

You chat with the bot on Telegram: send a **meal photo**, confirm or edit the AI estimate, and data lands in **PostgreSQL (Supabase)**. Weight, goals, and reminders stay scoped to your Telegram user ID. **Claude Vision** parses photos; a separate **nutritionist** flow answers free-text questions using your real stats. Scheduled jobs push **weekly charts** and optional **daily nudges**.

```
Telegram photo → Claude Vision (macros) → Confirm → Supabase
     ↑                                              ↓
  Commands / weight / goals / stats / report ← SQL (per user_id)
```

---

## Features

| Feature | Description |
|---------|-------------|
| 📸 **Photo meal logging** | Claude Vision estimates calories, protein, carbs, and fat; hand in frame helps portion calibration |
| ✏️ **Confirmation flow** | Inline Yes / Edit before the meal is stored |
| 📝 **Manual /log** | Fallback entry when you can’t send a photo |
| ⚖️ **Weight tracking** | Log weight (lbs); trendline on weekly weight chart |
| 🎯 **/setgoal** | Calorie + protein + weight goals from current weight, target weight, and activity level |
| 📊 **/stats & /report** | Today vs goals; weekly views with **dark-themed** calorie, protein, and weight charts (matplotlib) |
| ⏰ **Reminders** | Noon and evening nudges if you haven’t logged yet (toggle per user) |
| 📅 **Weekly graph delivery** | Calorie, protein, and weight charts pushed on **Mondays** (see Scheduling) |
| 💬 **Nutritionist mode** | Free-text questions answered with **your** goals, macros, and history injected |
| 🌙 **Logical “today”** | Days roll at **3:00 AM US/Eastern** so late-night logs count toward the day you mean |
| 🔐 **Access control** | Optional comma-separated `ALLOWED_USER_IDS` whitelist |

---

## Project structure

```
.
├── bot.py                 # Entry: DB init, handlers, JobQueue, polling
├── requirements.txt
├── render.yaml            # Render Background Worker blueprint
├── .env.example
├── PRIVATE_FILES.md       # What never goes in git
├── db/
│   ├── schema.py          # Supabase client + DDL docstring (run in SQL editor)
│   └── queries.py         # All database access (user-scoped)
├── handlers/
│   ├── meal.py            # Photo → Vision → confirm → insert
│   ├── log_manual.py      # /log manual entry
│   ├── weight.py          # Weight commands
│   ├── goals.py           # /setgoal conversation
│   ├── report.py          # /report, /stats
│   ├── reminders.py       # /reminders toggles
│   └── nutritionist.py    # Catch-all text → Claude + context
├── graphs/
│   └── charts.py          # Dark-theme chart PNGs + insight captions
├── scheduler/
│   └── jobs.py            # Weekly charts + daily nudges (UTC times)
└── utils/
    └── parser.py          # Claude Vision meal analysis
```

---

## Getting started

### Prerequisites

- **Python 3.11+** (see `.python-version`)
- A **Telegram bot token** ([@BotFather](https://t.me/BotFather))
- An **[Anthropic API key](https://console.anthropic.com)**
- A **[Supabase](https://supabase.com)** project — run the **DDL** from the docstring at the top of `db/schema.py` in the SQL Editor, then use the **service_role** key server-side (see Environment)

### 1. Install dependencies

```bash
cd "Fitness Agent"
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Fill in keys (see table below). Never commit .env — it is gitignored.
```

### 3. Verify database connectivity

```bash
python3 -c "from dotenv import load_dotenv; load_dotenv(); from db.schema import initialize_db; initialize_db(); print('OK')"
```

### 4. Run the bot

```bash
python3 bot.py
```

Stop any second copy using the same bot token (e.g. local vs cloud), or polling will conflict.

---

## Environment variables

Add these to `.env` for local runs, and mirror them in **Render → Environment** for production. Details: `.env.example` and `PRIVATE_FILES.md`.

| Variable | Required | Description |
|----------|----------|-------------|
| `TELEGRAM_BOT_TOKEN` | **Yes** | Bot token from BotFather |
| `ANTHROPIC_API_KEY` | **Yes** | Vision (meal photos) + nutritionist text |
| `SUPABASE_URL` | **Yes** | Project URL |
| `SUPABASE_KEY` | **Yes** | **service_role** JWT (bypasses RLS for this server-side bot) |
| `ALLOWED_USER_IDS` | No* | Comma-separated Telegram numeric user IDs; **empty = anyone can use the bot (dev only)** |

\*Set `ALLOWED_USER_IDS` before sharing the bot link.

---

## Scheduling (UTC)

Jobs use the python-telegram-bot **JobQueue** (APScheduler). From `scheduler/jobs.py`:

| Job | When |
|-----|------|
| Weekly charts | **Daily at 08:00 UTC**; sends calorie, protein, and weight charts only if it’s **Monday** |
| Noon nudge | **12:00 UTC** — pings users who enabled the slot and haven’t logged “today” |
| Evening nudge | **19:00 UTC** — same logic |

“Today” for meal/nudge logic follows **3:00 AM America/New_York** (see `db/queries.py`).

---

## Deployment (Render)

- Service type: **Background Worker** (not a Web Service) — see `render.yaml`.
- **Build:** `pip install -r requirements.txt`
- **Start:** `python bot.py`
- Set all environment variables in the Render dashboard (same names as `.env`).
- Choose a region close to your Supabase project for lower DB latency.

---

## Costs

Usage is billed by **Anthropic** (Claude Vision on meal photos, Sonnet for nutritionist chat) and **Supabase** within your plan. There is no bundled pricing; costs depend on how often you log meals and chat. Monitor usage in the Anthropic and Supabase dashboards.

---

## Development notes

- All DB access should go through `db/queries.py`; every query is scoped by `user_id`.
- Schema changes: follow additive-only guidance in `CLAUDE.md` / `db/schema.py`.
- You may see a benign **PTBUserWarning** about `per_message=False` on some `ConversationHandler`s at startup.

---

## Acknowledgments

- [Anthropic Claude](https://anthropic.com/) — meal vision (`claude-opus-4-6`) and nutritionist replies (`claude-sonnet-4-6`)
- [Supabase](https://supabase.com/) — PostgreSQL + API
- [python-telegram-bot](https://python-telegram-bot.org/) — async bot and JobQueue
- [matplotlib](https://matplotlib.org/) — charts

---

<div align="center">
<sub>Personal fitness tracker · Python, Telegram, Supabase, and Claude · Multi-user-ready, self-hosted</sub>
</div>
