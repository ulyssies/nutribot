# Private and sensitive paths

This file lists what **must not** appear in a public Git repository. It contains **no** secret values—only paths and patterns to keep local or in your host’s secret store (e.g. Render environment variables).

---

## Never commit (credentials and local env)

| Path / pattern | Why |
|----------------|-----|
| `.env` | Live credentials: `TELEGRAM_BOT_TOKEN`, `SUPABASE_URL`, `SUPABASE_KEY` (service role), `ANTHROPIC_API_KEY`, `ALLOWED_USER_IDS`. |
| `.env.*` | Other environment variants, unless you explicitly whitelist a template. |
| `*.pem`, `*.key`, `id_rsa`, `id_ed25519` | TLS or SSH private keys. |
| `credentials.json`, `service-account*.json` | Common names for cloud API credentials. |

Use **`.env.example`** only as a template with placeholders; that file **is** safe to commit.

---

## Never commit (generated / local tooling)

| Path / pattern | Why |
|----------------|-----|
| `.venv/`, `venv/`, `env/` | Local Python environments. |
| `__pycache__/`, `*.py[cod]` | Bytecode. |
| `.pytest_cache/`, `.coverage`, `htmlcov/` | Test artifacts. |
| `*.log` | May contain debug output or tokens if misconfigured. |
| `.DS_Store` | macOS metadata. |
| `.idea/`, `.vscode/` (optional) | Editor state; often excluded to avoid noise. |

---

## Keep out of public repos if you prefer (not necessarily secret)

| Path | Why |
|------|-----|
| `.claude/session-notes.md` | Personal session history; no API keys by design, but you may treat it as private. |

---

## Where secrets should live instead

- **Local:** `.env` (gitignored), never shared or pasted into issues.
- **Render (or similar):** Dashboard → Environment → same variable **names** as `.env.example`, real values only in the platform UI.

Rotating a leaked key: revoke or regenerate in Telegram / Supabase / Anthropic, then update `.env` and Render.
