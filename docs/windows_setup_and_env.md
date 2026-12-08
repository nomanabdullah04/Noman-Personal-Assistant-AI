# Windows Installation, Environment, Database & AI Model Guide

## 1. Prerequisites (Windows 10/11)
- **Python 3.12+** (this workspace includes a Conda-layout environment in `.\venv\python.exe`)
- **Node.js 20+** and **npm** (verified with `v24.18.0` / `11.16.0`)
- Optional: **Ollama for Windows** (`https://ollama.com/download/windows`) for local AI fallback
- Optional: **PostgreSQL 15+** for production deployment (SQLite works out of the box locally)

## 2. Installing Dependencies
```powershell
# Backend Python dependencies
cd "d:\Noman Personal AI Assistant"
.\venv\python.exe -m pip install -r .\backend\requirements.txt

# Frontend npm dependencies
cd "d:\Noman Personal AI Assistant\frontend"
npm install
```
*(If creating a brand-new standard Python venv on another Windows machine: `python -m venv venv` then `.\venv\Scripts\python.exe -m pip install -r .\backend\requirements.txt`.)*

## 3. Environment Configuration (`.env`)
Place all tokens and settings in `d:\Noman Personal AI Assistant\.env` (never commit `.env` to Git):

| Variable | Required? | Purpose |
| :--- | :--- | :--- |
| `DATABASE_URL` | Optional | Defaults to local SQLite (`backend/noman_assistant.db`). Set `postgresql+psycopg2://...` for PostgreSQL. |
| `CORS_ORIGINS` | Yes (Dashboard) | Comma-separated allowed frontend URLs (e.g. `http://localhost:5173`). Wildcard `*` is blocked. |
| `AI_PRIMARY_PROVIDER` | Yes | `groq` (recommended) or `ollama`. |
| `AI_FALLBACK_PROVIDER` | Optional | Leave blank to disable fallback, or set `ollama`. |
| `GROQ_API_KEY` | Yes (for Groq) | API key from https://console.groq.com/ |
| `GROQ_MODEL` | Yes (for Groq) | e.g. `openai/gpt-oss-120b` (check active models in Groq Console). |
| `OLLAMA_ENABLED` | Optional | `true` to enable local Ollama inference. |
| `OLLAMA_BASE_URL` / `OLLAMA_MODEL` | Optional | Defaults to `http://localhost:11434` and `llama3.2`. |
| `WHATSAPP_ACCESS_TOKEN` | Yes (WhatsApp) | Meta Cloud API temporary or System User token. |
| `WHATSAPP_PHONE_NUMBER_ID` | Yes (WhatsApp) | Meta test or production Phone Number ID. |
| `WHATSAPP_VERIFY_TOKEN` | Yes (WhatsApp) | Secret string matching Meta Webhook Verify Token. |
| `WHATSAPP_APP_SECRET` | Yes (WhatsApp) | Meta App Secret for `X-Hub-Signature-256` verification. |
| `ADMIN_USERNAME` | Yes (Admin) | Owner login username. |
| `ADMIN_PASSWORD_HASH` | Yes (Admin) | PBKDF2-SHA256 hash generated locally (see below). |
| `ADMIN_JWT_SECRET` | Yes (Admin) | Long random secret string for signing Bearer JWTs. |
| `TAVILY_API_KEY` | Optional | Optional web search API key (free DuckDuckGo fallback works if blank). |

### Generate `ADMIN_PASSWORD_HASH` and `ADMIN_JWT_SECRET` in PowerShell
```powershell
cd "d:\Noman Personal AI Assistant\backend"
..\venv\python.exe -c "from app.core.security import hash_password; print(hash_password('YourStrongPassword123!'))"
..\venv\python.exe -c "import secrets; print(secrets.token_urlsafe(48))"
```

## 4. Database Setup & Alembic Migrations
```powershell
cd "d:\Noman Personal AI Assistant\backend"

# Apply all migrations (creates SQLite DB or updates PostgreSQL)
..\venv\python.exe -m alembic upgrade head

# Check current migration revision
..\venv\python.exe -m alembic current
```
If you switch to PostgreSQL later, update `DATABASE_URL` in `.env` and run `alembic upgrade head` against the empty PostgreSQL database.
