<div align="center">

```
███████╗██╗████████╗███╗   ██╗███████╗███████╗███████╗
██╔════╝██║╚══██╔══╝████╗  ██║██╔════╝██╔════╝██╔════╝
█████╗  ██║   ██║   ██╔██╗ ██║█████╗  ███████╗███████╗
██╔══╝  ██║   ██║   ██║╚██╗██║██╔══╝  ╚════██║╚════██║
██║     ██║   ██║   ██║ ╚████║███████╗███████║███████║
╚═╝     ╚═╝   ╚═╝   ╚═╝  ╚═══╝╚══════╝╚══════╝╚══════╝

 █████╗  ██████╗ ███████╗███╗   ██╗████████╗
██╔══██╗██╔════╝ ██╔════╝████╗  ██║╚══██╔══╝
███████║██║  ███╗█████╗  ██╔██╗ ██║   ██║   
██╔══██║██║   ██║██╔══╝  ██║╚██╗██║   ██║   
██║  ██║╚██████╔╝███████╗██║ ╚████║   ██║   
╚═╝  ╚═╝ ╚═════╝ ╚══════╝╚═╝  ╚═══╝   ╚═╝   
```

**Telegram bot for meal photos, macros, weight, goals, dark weekly charts, and an AI nutritionist — backed by Supabase.**

[![Status](https://img.shields.io/badge/Status-Active-22c55e?style=for-the-badge)](.)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://python.org)
[![Claude](https://img.shields.io/badge/Claude_AI-191919?style=for-the-badge&logo=anthropic&logoColor=white)](https://anthropic.com)
[![Supabase](https://img.shields.io/badge/Supabase-3ECF8E?style=for-the-badge&logo=supabase&logoColor=white)](https://supabase.com)
[![Telegram](https://img.shields.io/badge/Telegram_Bot-26A5E4?style=for-the-badge&logo=telegram&logoColor=white)](https://core.telegram.org/bots)

> Personal tool — built for private fitness tracking with multi-user-ready design. Not a SaaS. Host it yourself, plug in your keys, and invite only the Telegram accounts you trust.

</div>

---

## How it works

Send a meal photo to the bot on Telegram. Claude Vision estimates the macros using your hand as a portion reference. Confirm or edit, and data lands in PostgreSQL via Supabase — scoped to your Telegram user ID. Free-text questions get answered by a nutritionist persona with your real stats injected. Weekly charts and daily nudges run on a schedule.

```
Telegram photo → Claude Vision (macros) → Confirm → Supabase
     ↑                                              ↓
  Commands / weight / goals / stats / report ← SQL (per user_id)
```

---

## Features

| Feature | Description |
|---------|-------------|
| Photo meal logging | Claude Vision estimates calories, protein, carbs, and fat — hand in frame helps portion calibration |
| Confirmation flow | Inline Yes / Edit before the meal is stored |
| Manual /log | Fallback entry when you can't send a photo |
| Weight tracking | Log weight in lbs — trendline on weekly chart |
| /setgoal | Calorie, protein, and weight goals derived from current weight, target, and activity level |
| /stats and /report | Today vs goals — weekly views with dark-themed calorie, protein, and weight charts |
| Reminders | Noon and evening nudges if you haven't logged yet — toggle per user |
| Weekly graph delivery | Calorie, protein, and weight charts pushed every Monday |
| Nutritionist mode | Free-text questions answered with your goals, macros, and history injected as context |
| Logical today | Days roll at 3:00 AM Eastern so late-night logs count toward the day you mean |
| Access control | Optional comma-separated ALLOWED_USER_IDS whitelist |

---

## Project Structure

```
.
├── bot.py                 # Entry: DB init, handlers, JobQueue, polling
├── requirements.txt
├── render.yaml            # Render Background Worker blueprint
├── .env.example
├── db/
│   ├── schema.py          # Supabase client + DDL (run in SQL editor)
│   └── queries.py         # All database access — user-scoped
├── handlers/
│   ├── meal.py            # Photo → Vision → confirm → insert
│   ├── log_manual.py      # /log manual entry
│   ├── weight.py          # Weight commands
│   ├── goals.py           # /setgoal conversation
│   ├── report.py          # /report and /stats
│   ├── reminders.py       # /reminders toggles
│   └── nutritionist.py    # Catch-all text → Claude + context
├── graphs/
│   └── charts.py          # Dark-theme chart PNGs with insight captions
├── scheduler/
│   └── jobs.py            # Weekly charts and daily nudges
└── utils/
    └── parser.py          # Claude Vision meal analysis
```

---

## Getting Started

### Prerequisites

- Python 3.11+
- A Telegram bot token from [@BotFather](https://t.me/BotFather)
- An [Anthropic API key](https://console.anthropic.com)
- A [Supabase](https://supabase.com) project — run the DDL from `db/schema.py` in the SQL Editor, then use the service_role key

### 1. Install dependencies

```bash
cd "Fitness Agent"
pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
# Fill in keys — never commit .env
```

### 3. Verify database connectivity

```bash
python3 -c "from dotenv import load_dotenv; load_dotenv(); from db.schema import initialize_db; initialize_db(); print('OK')"
```

### 4. Run the bot

```bash
python3 bot.py
```

---

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| TELEGRAM_BOT_TOKEN | Yes | Bot token from BotFather |
| ANTHROPIC_API_KEY | Yes | Vision (meal photos) and nutritionist replies |
| SUPABASE_URL | Yes | Project URL |
| SUPABASE_KEY | Yes | service_role JWT — bypasses RLS for server-side use |
| ALLOWED_USER_IDS | No | Comma-separated Telegram user IDs — empty means anyone can use the bot (dev only) |

---

## Scheduling

All times UTC. Jobs run via python-telegram-bot JobQueue.

| Job | When |
|-----|------|
| Weekly charts | Monday at 08:00 UTC |
| Noon nudge | 12:00 UTC — only if user hasn't logged today |
| Evening nudge | 19:00 UTC — same logic |

Today follows a 3:00 AM America/New_York boundary.

---

## Deployment

Service type on Render: **Background Worker** — not a Web Service. See `render.yaml`.

- Build: `pip install -r requirements.txt`
- Start: `python bot.py`
- Set all environment variables in the Render dashboard
- Choose a region close to your Supabase project

---

## Development Notes

- All DB access goes through `db/queries.py` — every query is scoped by user_id
- Schema changes must be additive only — never drop or rename columns
- A benign PTBUserWarning about per_message=False may appear on startup

---

## Acknowledgments

- [Anthropic Claude](https://anthropic.com/) — meal vision and nutritionist replies
- [Supabase](https://supabase.com/) — PostgreSQL and API
- [python-telegram-bot](https://python-telegram-bot.org/) — async bot and JobQueue
- [matplotlib](https://matplotlib.org/) — chart generation

---

<div align="center">
<sub>Personal fitness tracker · Python, Telegram, Supabase, and Claude · Multi-user-ready, self-hosted</sub>
</div>
