# Phase 11: Security Review Checklist, Hardening & Backup Guidance

## 1. Security Review Checklist & Implemented Fixes

| Area | Control Verified / Hardening Added |
| :--- | :--- |
| **Owner Auth & RBAC** | `PBKDF2-SHA256` (200k iterations, constant-time `hmac.compare_digest`) + HS256 JWT with `role="owner"` and strict `sub == ADMIN_USERNAME` verification in `app/core/security.py`. |
| **Admin Endpoint Protection** | All `/api/admin/*` endpoints (except `/login`) enforce `require_owner`, failing closed (`401`/`403`) if credentials are missing, expired, wrong role, or `.env` auth is unconfigured. |
| **Secret Storage** | All keys (`GROQ_API_KEY`, `WHATSAPP_*`, `ADMIN_*`, `TAVILY_API_KEY`) use `SecretStr` from `.env` only; never persisted in DB or returned to frontend bundles. |
| **WhatsApp Webhook Security** | `GET` verifies `hub.verify_token`; `POST` verifies `X-Hub-Signature-256` over raw request bytes and is **always enforced** when `APP_ENV=production`. |
| **Rate Limiting & Validation** | Sliding-window `RateLimitMiddleware` (`RATE_LIMIT_AUTH_PER_MINUTE=10`, `RATE_LIMIT_CHAT_PER_MINUTE=40`, `RATE_LIMIT_DEFAULT_PER_MINUTE=120`) + strict Pydantic validation. |
| **SQL Injection Prevention** | Zero f-string/raw SQL interpolation; all DB operations use parameterized SQLAlchemy ORM queries. |
| **Memory & Document Isolation** | All queries scope by `contact_id` (`ContactService`, `MemoryService`, `RAGService`); sensitive memories (passwords, OTPs, cards, NIDs, tokens) are rejected. |
| **Prompt Injection Defense** | `SafetyApprovalGuard` neutralizes injection directives in both incoming messages and untrusted RAG/memory context, and blocks autonomous commitment/impersonation. |
| **Tuition Approval Integrity** | Backend state machine allows `approved` / `ApprovedSchedule` creation **only** via verified owner `Approval` records (plus student agreement for alternate times). |
| **Duplicate Webhook Protection** | `Message.external_message_id` uniqueness + pre-check skips duplicate webhook deliveries before AI execution. |
| **Audit Logs & Safe Errors** | Sensitive owner mutations write `AuditLog`; global exception handler returns generic `500` without tracebacks; `SensitiveDataLogFilter` redacts tokens/secrets from logs. |
| **CORS & Security Headers** | Wildcard `*` origins stripped; methods/headers restricted; `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store` on `/api/admin/*`. |
| **File Upload Validation** | `.pdf`, `.txt`, `.md` allowlist, `MAX_UPLOAD_FILE_BYTES` (5 MB) stream cap, `%PDF-` header & binary check, path traversal sanitization (`Path(name).name`). |

---

## 2. Backup & Recovery Guidance

### A. Local SQLite Backup (Windows PowerShell)
Stop the API server briefly (or use SQLite online backup) and copy `backend/noman_assistant.db`:
```powershell
$stamp = Get-Date -Format "yyyyMMdd_HHmmss"
New-Item -ItemType Directory -Force -Path ".\backups" | Out-Null
Copy-Item ".\backend\noman_assistant.db" ".\backups\noman_assistant_$stamp.db"
```
**Restore:** Stop the server and copy the backup file back to `.\backend\noman_assistant.db`, then run `..\venv\python.exe -m alembic upgrade head`.

### B. Production PostgreSQL Backup & Restore
```bash
# Daily compressed backup
pg_dump "$DATABASE_URL" --format=custom --file="noman_assistant_$(date +%Y%m%d_%H%M%S).dump"

# Restore into a fresh database
pg_restore --clean --if-exists --dbname="$DATABASE_URL" noman_assistant_YYYYMMDD_HHMMSS.dump
```

### C. Secrets & `.env` Recovery / Rotation
- Never back up `.env` to public Git repositories; store an encrypted offline copy in a password manager.
- If a token is exposed:
  1. Revoke/regenerate `GROQ_API_KEY` in Groq Console and `WHATSAPP_ACCESS_TOKEN` / `WHATSAPP_APP_SECRET` in Meta App Dashboard.
  2. Rotate `ADMIN_JWT_SECRET` (immediately invalidates all active admin sessions) and update `ADMIN_PASSWORD_HASH` if needed.
  3. Inspect `/api/admin/audit-logs` for any unauthorized actions.
