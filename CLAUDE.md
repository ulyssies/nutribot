# CLAUDE.md

This file is the source of truth for Claude Code in this project. Read it fully before acting. Agents must read it before scoped work.

---

## Project Overview

A Telegram bot for fitness tracking. Users log meals by sending a photo — Claude Vision API estimates calories and macros. Tracks body weight, generates dark-themed weekly graphs (calorie, protein, and weight charts via matplotlib), sends daily nudges, produces on-demand stats and reports, answers free-text nutrition questions via a Claude-powered nutritionist persona, and calculates personalised calorie/protein goals. Built initially for personal use with the intention of opening access to friends — multi-user architecture is a first-class requirement from day one.

**Status:** Active development

---

## Stack

- **Bot framework:** python-telegram-bot (v20+, async)
- **Language:** Python 3.11
- **Database:** Supabase (PostgreSQL via supabase-py)
- **Graphing:** matplotlib
- **Scheduling:** APScheduler (weekly graph delivery)
- **Package manager:** pip
- **Config:** python-dotenv (`.env` for tokens and Supabase credentials)
- **AI:** Anthropic Claude API (natural language meal parsing, progress insights)

---

## Deployment

- **Runtime:** Render (Python service, always on)
- **Database:** Supabase — PostgreSQL, persistent, lives independently of the server
- **Environment:** Copy `.env.example` → `.env`. Required keys:
  - `TELEGRAM_BOT_TOKEN`
  - `SUPABASE_URL`
  - `SUPABASE_KEY`
  - `ANTHROPIC_API_KEY`
- **Scheduling:** APScheduler runs inside the bot process — weekly graphs fire every Monday at 8 AM

---

## Project Structure

```
fitness-agent/
├── bot.py                  # Entry point — registers handlers, starts polling
├── handlers/
│   ├── meal.py             # Photo → Claude Vision → confirm/edit → insert_meal
│   ├── log_manual.py       # /log — manual calorie entry fallback (photo-first redirect)
│   ├── weight.py           # Weight logging handler (lbs)
│   ├── report.py           # /report (weekly + charts) and /stats (today)
│   ├── goals.py            # Goal setting with auto calorie/protein calculation
│   ├── reminders.py        # /reminders — toggle noon/evening nudges
│   └── nutritionist.py     # Free-text catch-all → Claude nutritionist with user context
├── db/
│   ├── schema.py           # SQLite schema + additive migration helpers (→ Supabase soon)
│   └── queries.py          # All DB queries — no direct DB calls outside this file
├── graphs/
│   └── charts.py           # Dark-themed charts: calorie, protein, weight, daily stats
├── scheduler/
│   └── jobs.py             # Weekly graphs (Mon 08:00 UTC), noon + evening nudges
├── utils/
│   └── parser.py           # Claude Vision API meal photo analysis
├── .env.example            # Template — commit this, never .env
├── requirements.txt
├── .claude/                # Claude Code config (do not modify agents/commands manually)
└── CLAUDE.md
```

---

## Multi-User Architecture

This bot is designed for multiple users from day one. Key rules:

- Every table includes a `user_id` column (Telegram user ID as integer)
- Every query filters by `user_id` — never return cross-user data
- Access is controlled via a registration flow:
  - New users who message the bot are checked against the `users` table
  - Unregistered users are either auto-registered or held pending approval
  - A whitelist approach will be used during the initial rollout — access granted manually
- The architecture must support adding new users without any code changes

---

## Conventions

- **Naming:** snake_case for all Python (variables, functions, files, modules)
- **Commits:** Conventional commits (`feat:`, `fix:`, `chore:`, `docs:`)
- **Branches:** `feature/`, `fix/`, `chore/` prefixes
- **Error handling:** Never swallow errors silently. Always log with context. Telegram handler errors must reply to the user with a friendly message, not crash.
- **Comments:** Explain *why*, not *what*. Remove all debug comments before commit.
- **Tests:** pytest — cover db/queries.py and utils/parser.py at minimum
- **Database:** All queries go through `db/queries.py` using the supabase-py client. No raw SQL or direct Supabase client calls outside this file.
- **User isolation:** Every query must include a `user_id` filter. Returning cross-user data is a critical bug.
- **Async:** All handlers are async. Use `await` consistently — no blocking calls in handlers.

---

## Design System

This is a bot — no frontend UI. Telegram message formatting uses:

- **Bold** (`*text*`) for labels and section headers in messages
- Plain text for values
- Emojis used sparingly for visual parsing (e.g. 🥗 meals, ⚖️ weight, 📊 reports)
- Inline keyboards for confirmation prompts (Yes/No, goal selection)
- No HTML parse mode unless explicitly needed

---

## Do Not Touch

- `.env` files — never read, never modify, never commit
- Supabase dashboard — schema changes go through `db/schema.py` notes only, never manual edits in the dashboard
- `db/schema.py` — migrations must be additive only (add columns/tables, never drop or rename). Destructive changes will break existing user data.
- Never expose `SUPABASE_KEY` or `ANTHROPIC_API_KEY` in any log, message, or response

---

## Current Priorities

1. **Apply Supabase DDL** — create a Supabase project, run the DDL from the docstring in `db/schema.py` in the SQL editor, then fill in `SUPABASE_URL` and `SUPABASE_KEY` (service_role key) in `.env`
2. **Set `ALLOWED_USER_IDS`** in `.env` with your Telegram user ID(s) before testing
3. **Deploy to Render** — push to GitHub, connect the repo in Render, add all five env vars, confirm the worker stays running

---

## Known Issues

- **Supabase DDL not yet applied** — `db/schema.py` and `db/queries.py` are fully migrated to supabase-py; the Supabase project and tables still need to be created manually
- **PTBUserWarning on startup** — benign `per_message=False` warning from goals_handler and photo_meal_handler; cosmetic only

---

## Session Notes

Detailed session history lives in `.claude/session-notes.md`. The context-manager agent maintains it. Run `/session-end` at the end of every work session.
