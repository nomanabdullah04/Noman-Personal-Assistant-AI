# Deployment Options & Troubleshooting Guide

## 1. Deployment Options

### Option A: Local Computer (Development & Live Test-Number Testing)
Best for learning, local dashboard management, and testing Meta's WhatsApp Test Number without hosting fees.
1. Start the backend on `http://127.0.0.1:8000` and frontend on `http://localhost:5173`.
2. Meta Cloud API requires a public **HTTPS** callback URL for webhooks. On your Windows PC, use **Cloudflare Tunnel** (`cloudflared tunnel --url http://127.0.0.1:8000`) or **ngrok** (`ngrok http 8000`) to get a temporary HTTPS URL pointing to your local backend.
3. Set `https://<your-tunnel-domain>/api/whatsapp/webhook/` in the Meta App Dashboard.
- **Pros:** Free, fast iteration, can use local Ollama models.
- **Cons:** Assistant only responds while your PC and tunnel are running.

### Option B: Cloud Hosting (24/7 Production Deployment)
Suitable once you want the assistant running continuously:
- **Backend + Database:** Deploy FastAPI (`uvicorn app.main:app --host 0.0.0.0 --port 8000`) on a Linux VPS (Ubuntu + Nginx/Caddy + systemd), Render, Railway, or Fly.io, paired with managed **PostgreSQL** (`DATABASE_URL=postgresql+psycopg2://...`).
- **Frontend:** Build static assets (`npm run build` → `frontend/dist/`) and host on Cloudflare Pages, Vercel, Netlify, or serve behind Nginx, setting `VITE_API_BASE_URL` to your HTTPS backend domain and `CORS_ORIGINS` on the backend to your HTTPS frontend domain.
- **Production `.env` Checklist:**
  - Set `APP_ENV=production` and `DEBUG=false` (forces `X-Hub-Signature-256` verification on all WhatsApp webhooks).
  - Use a strong PostgreSQL password, a fresh `ADMIN_JWT_SECRET`, and a permanent Meta System User `WHATSAPP_ACCESS_TOKEN`.
  - Run `alembic upgrade head` on the production database before starting Uvicorn.

---

## 2. Troubleshooting Guide

| Symptom | Likely Cause | Fix |
| :--- | :--- | :--- |
| `.\venv\Scripts\python.exe` not found | Workspace `venv` uses Conda layout (`.\venv\python.exe`). | Always invoke `.\venv\python.exe` from root (or `..\venv\python.exe` from `backend/`). |
| `401 Owner authentication is not configured` | `ADMIN_USERNAME`, `ADMIN_PASSWORD_HASH`, or `ADMIN_JWT_SECRET` is empty in `.env`. | Generate hash & JWT secret (see `docs/windows_setup_and_env.md`) and restart Uvicorn. |
| `503` on `/api/chat/test/` | `GROQ_API_KEY` missing/invalid and Ollama fallback disabled or not running. | Add valid `GROQ_API_KEY` in `.env`, or run `ollama serve` and enable fallback. |
| `403` on `GET /api/whatsapp/webhook/` | `WHATSAPP_VERIFY_TOKEN` doesn't match Meta Dashboard or is blank. | Ensure `.env` and Meta Webhook Verify Token match exactly and restart backend. |
| `403` on `POST /api/whatsapp/webhook/` | `WHATSAPP_APP_SECRET` wrong or missing `X-Hub-Signature-256` header. | Copy **App Secret** from Meta App Settings → Basic into `.env`. |
| WhatsApp reply fails (`HTTP 400`, code `131047`) | 24-hour customer service window expired, or recipient not in test allowlist. | Add recipient in Meta API Setup **To** list, or reply within 24h of user message. |
| Frontend CORS error in browser | `CORS_ORIGINS` in `.env` doesn't include frontend origin. | Set `CORS_ORIGINS=http://localhost:5173` in `.env` and restart backend. |
| `429 Too Many Requests` | Rate limit reached on login/chat/API. | Wait `Retry-After` seconds or tune `RATE_LIMIT_*` values in `.env`. |
