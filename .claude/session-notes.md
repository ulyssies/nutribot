# Session Notes

Maintained by the context-manager agent. Do not edit manually — use `/session-end` to write entries.

---

## 2026-03-30 — Initial build + photo-based meal logging pivot

### Built / Changed

- **CLAUDE.md** — customized all [CUSTOMIZE] markers; updated stack to Supabase + Anthropic Claude API; added multi-user architecture section; updated Do Not Touch rules for Supabase/API keys
- **.claude/agents/code-reviewer.md** — added Critical checks: missing `user_id` filter on queries, direct Supabase calls outside `db/queries.py`, explicit flag on `SUPABASE_KEY` and `ANTHROPIC_API_KEY`
- **.claude/agents/debugger.md** — added stack-specific error pattern section: Supabase APIError/RLS, PTB ConversationHandler state issues, Anthropic auth/rate limits, Render deployment gotchas
- **db/schema.py** — SQLite schema with users, meals (+ protein/carbs/fat/photo_url/confirmed columns), weight_logs, user_reminders tables; additive migration helper `_add_column_if_missing`
- **db/queries.py** — full query layer: ensure_user (seeds default reminders), insert_meal, get_meals_today, has_logged_today, get_todays_calories, get_weekly_calories, get_recent_meals, weight queries, reminder queries (get_user_reminders, toggle_reminder, get_users_with_reminder_enabled)
- **utils/parser.py** — replaced regex parser with Claude Vision API (AsyncAnthropic); structured prompt for meal photo analysis with hand-as-portion-reference; JSON extraction with fallback regex
- **handlers/meal.py** — replaced /log ConversationHandler with photo-based handler; flow: photo → Vision API → confirmation keyboard (Yes/Edit) → insert_meal or correction loop
- **handlers/weight.py** — weight logging in lbs (column name `weight_kg` is legacy, stores lbs values)
- **handlers/goals.py** — /setgoal auto-calculates daily calories + protein from current weight, goal weight, and activity level (4-option inline keyboard); saves all three goals atomically via set_goals()
- **handlers/report.py** — added protein goal display; shows macros from recent meals
- **handlers/reminders.py** — new file; /reminders command with inline toggle buttons for noon/evening nudges
- **scheduler/jobs.py** — added noon (12:00 UTC) and evening (19:00 UTC) daily reminder jobs; checks has_logged_today() before sending nudge
- **bot.py** — registered photo_meal_handler, reminders_handler, reminder_toggle_handler; removed /log entry from help text
- **requirements.txt** — added anthropic==0.25.0
- **.env** — created with TELEGRAM_BOT_TOKEN (set), ANTHROPIC_API_KEY (placeholder), SUPABASE_URL/KEY (placeholders)
- **Fixed** Python 3.9 compatibility — added `from __future__ import annotations` to db/queries.py, utils/parser.py, handlers/weight.py

### Decisions Made

- **Stayed on SQLite for now** — full feature set is working locally; Supabase migration is next before any friend access. No point migrating an untested schema.
- **Photo logging replaces /log entirely** — conversational text entry removed; Claude Vision is the only meal logging path. If Vision fails, bot tells user to try again.
- **Weight stored in lbs** — column name `weight_kg` kept as-is (legacy, no production data yet); all user-facing strings say lbs. Will rename cleanly during Supabase migration.
- **Reminders default to enabled** — noon + evening slots created for every user on first contact via ensure_user(); users can toggle off via /reminders.
- **Activity multiplier approach for goal calc** — no height/age/sex collected; uses weight × activity factor (13/15/17/19 cal per lb). Intentionally conservative. Users told to adjust after a few weeks of data.
- **photo_file_id stored as photo_url** — Telegram file IDs don't expire and don't require external storage. A real CDN URL can be added during Supabase migration if needed.

### Known Issues

- **ANTHROPIC_API_KEY not set** — photo logging will fail until user adds their Anthropic API key to .env. Bot returns a friendly error and asks user to try again.
- **Still on SQLite** — all db code works but must migrate to supabase-py before sharing with friends or deploying to Render.
- **PTBUserWarning on startup** — `per_message=False` warning from both goals_handler and photo_meal_handler. Benign but noisy. Can be suppressed by setting `per_message=True` and adjusting CallbackQueryHandler setup.
- **No whitelist/access control yet** — currently any Telegram user who finds the bot can use it. Must add before opening to friends.
- **/log command removed** — users who type /log get no response. Could add a handler that redirects them to send a photo.

### Next Steps

- Add `ANTHROPIC_API_KEY` to `.env` and test the photo logging flow end-to-end with a real meal photo
- Migrate `db/schema.py` and `db/queries.py` from SQLite to supabase-py (create Supabase project, run DDL, update client)
- Add whitelist-based access control to `ensure_user()` before sharing with friends
- Deploy to Render once Supabase is connected

---

## 2026-03-31 — 3am Eastern day boundary

### Built / Changed

- **db/queries.py** — added `_logical_today()` helper using `zoneinfo.ZoneInfo("America/New_York")`; if current Eastern time is before 3am, returns previous calendar date so late-night logs count toward the day that just ended. Updated all six "today" query functions to use it: `get_meals_today`, `has_logged_today`, `get_todays_macros`, `get_todays_calories`, `get_weekly_calories`, `get_weekly_protein`. `get_weight_logs` cutoff left as `datetime.date.today()` (30-day history window, offset irrelevant).

### Decisions Made

- **3am Eastern, not UTC midnight** — user's natural usage pattern ends around 2-3am; logging a late-night snack should count toward the day just finished, not inflate the next morning's totals.
- **`zoneinfo` (stdlib)** — no new dependency; handles EST/EDT DST automatically via `America/New_York`. Python 3.9+ required, already satisfied (project uses 3.11).
- **Only "today" queries affected** — weekly history queries (`get_weekly_calories`, `get_weekly_protein`) use `_logical_today()` as the window anchor so the 7-day view aligns with logical days. History lookup cutoff (`get_weight_logs`) unchanged.

### Known Issues

None new.

### Next Steps

- Migrate `db/schema.py` and `db/queries.py` from SQLite to supabase-py
- Add whitelist-based access control in `ensure_user()`
- Deploy to Render

---

## 2026-03-31 — Dark charts, nutritionist persona, protein emphasis, /stats, /log manual

### Built / Changed

- **graphs/charts.py** — complete rewrite with dark theme (#0a0a0a bg, #6366f1 accent, no spines, dark grid #1e1e1e); all chart functions now return `(BytesIO, insight_str)` tuple; added `generate_protein_chart()` (7-day protein bars vs goal); calorie chart adds dashed goal line + green/red bar coloring; weight chart adds numpy polyfit trendline over scatter points; insight captions generated per chart ("You hit your calorie goal X/7 days", "trending down X lbs/week")
- **db/queries.py** — added `get_weekly_protein(user_id)`, `get_nutritionist_context(user_id)` (full stats bundle: goals, weight, today macros, weekly avgs, recent meals, deficit estimate), `get_todays_macros(user_id)` (already existed, confirmed)
- **handlers/log_manual.py** — new file; `/log` is now manual-entry-only with photo-first redirect message; accepts inline args (`/log chicken, 650, 45, 60, 20`) or conversational entry; 1-state ConversationHandler
- **handlers/nutritionist.py** — new file; catches all free-text messages not handled by ConversationHandlers; pulls full user context via `get_nutritionist_context()`; calls `claude-sonnet-4-6` with nutritionist system prompt + user data injected; includes calculated deficit and timeline estimate in context; falls back to plain text if Markdown parse fails
- **handlers/report.py** — full rewrite; `/report` now shows protein average, best protein day, days hit protein goal (X/7); `/stats` shows remaining protein alongside calories; both use new chart tuple signatures; protein chart included in `/report`
- **scheduler/jobs.py** — weekly send now includes protein chart alongside calorie + weight; uses new `(buf, insight)` tuple signatures
- **bot.py** — registered `log_manual_handler`, `nutritionist_message_handler` (last, catch-all); updated help + start text

### Decisions Made

- **Chart functions return `(BytesIO, str)`** — insight string becomes Telegram photo caption; keeps chart generation and messaging logic cleanly decoupled
- **Nutritionist uses `claude-sonnet-4-6`** — faster and cheaper than Opus for conversational replies; Vision API (meal photos) keeps Opus for accuracy
- **Timeline calculated in Python, not by Claude** — deficit and weeks-to-goal computed deterministically and injected as context; Claude interprets and responds conversationally
- **TDEE estimate = weight × 15** — moderate activity assumed; no height/age/sex collected; flagged as estimate in context
- **`/log` is now manual-entry fallback** — bot message explicitly redirects to photo-first

### Known Issues

- **SQLite, not Supabase** — functional locally; must migrate before sharing or deploying
- **No access control** — any user who finds the bot can use it; whitelist needed before opening to friends
- **PTBUserWarning on startup** — benign `per_message=False` warning from goals_handler and photo_meal_handler

### Next Steps

- Migrate `db/schema.py` and `db/queries.py` from SQLite to supabase-py (create Supabase project, apply DDL, swap client)
- Add whitelist-based access control in `ensure_user()` — check user_id against allowed list before registering
- Deploy to Render once Supabase connected and access control in place

---
