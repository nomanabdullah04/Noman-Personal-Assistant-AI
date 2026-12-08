# API Reference & Manual Testing Guide

Interactive Swagger documentation is available whenever the backend is running at:
`http://127.0.0.1:8000/docs`

---

## 1. Public & Integration Endpoints

| Method | Path | Auth | Purpose |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | Public | Service status & database connectivity (`200` ok / `503` degraded) |
| `POST` | `/api/chat/test/` | Public (Dev/Test) | Test AI routing, language detection, greeting, intake, and safety checks |
| `GET` | `/api/whatsapp/webhook/` | Meta Verify Token | Meta webhook subscription verification (`hub.challenge`) |
| `POST` | `/api/whatsapp/webhook/` | `X-Hub-Signature-256` | Receives WhatsApp messages and delivery statuses |
| `POST` | `/api/tools/calculate` | Public (Rate-limited) | AST-safe arithmetic, percentages, powers, square roots |
| `POST` | `/api/tools/search` | Public (Rate-limited) | Web search with verified URLs (never invents citations) |

---

## 2. Owner-Authenticated Admin Endpoints (`Authorization: Bearer <token>`)

| Method | Path | Purpose |
| :--- | :--- | :--- |
| `POST` | `/api/admin/auth/login` | Exchange owner username & password for Bearer token |
| `GET` | `/api/admin/auth/me` | Verify active owner session |
| `GET` | `/api/admin/overview` | Dashboard totals and provider/WhatsApp readiness |
| `GET` | `/api/admin/contacts` | List or search contacts (`?search=`) |
| `GET` | `/api/admin/contacts/{id}` | View single contact profile |
| `GET` | `/api/admin/contacts/{id}/messages` | View authorized conversation history for one contact |
| `GET/POST` | `/api/admin/contacts/{id}/memories` | View or upsert contact-isolated memory |
| `PUT/DELETE` | `/api/admin/contacts/{id}/memories/{mem_id}` | Edit or delete scoped contact memory (audited) |
| `GET` | `/api/admin/tuition-requests` | List tuition requests (`?status=pending_approval`) |
| `POST` | `/api/admin/tuition-requests/{id}/decision` | Owner `approve`, `reject`, `request_more_information`, or `propose_alternate_time` |
| `GET` | `/api/admin/schedules` | View confirmed/cancelled schedules |
| `POST` | `/api/admin/schedules/{id}/cancel` | Owner schedule cancellation |
| `GET/PUT` | `/api/admin/ai-settings` | View/update non-secret `ProviderConfig` settings |
| `GET` | `/api/admin/whatsapp-settings` | View boolean WhatsApp configuration status (no secrets) |
| `GET` | `/api/admin/monitoring` | Message delivery & tuition status counts |
| `GET` | `/api/admin/audit-logs` | Immutable owner & system audit trail |
| `POST/GET/DELETE` | `/api/admin/documents...` | Upload `.pdf`/`.txt`/`.md`, list, ask, or delete indexed documents |
| `POST` | `/api/admin/rag/query` | Query RAG passages scoped to contact or shared knowledge base |

---

## 3. Manual Test Walkthrough (After Filling `.env`)
1. **Health & Swagger:** Open `http://127.0.0.1:8000/health` and `http://127.0.0.1:8000/docs`.
2. **Greeting & Multilingual Test (`POST /api/chat/test/`):**
   - Call with `whatsapp_number: "+8801700000010"`, `contact_name: "Rafi"`, `message: "Hi, explain recursion"` → verify greeting is sent (`greeting_sent: true`).
   - Send a second message for `+8801700000010` → verify `greeting_sent: false` (never repeated).
   - Repeat with Bangla and Banglish inputs to verify language matching.
3. **Tuition & Approval Test:**
   - Send a tuition inquiry via `/api/chat/test/`, answer 1–2 follow-ups, confirm summary (`pending_approval`).
   - Open `http://localhost:5173`, sign in with `ADMIN_USERNAME` and your password, go to **Pending Approvals**, test **Propose Alternate Time**, reply `"Yes"` as the contact, and confirm the schedule appears under **Approved Schedules**.
4. **WhatsApp Test Number:** Expose port `8000` over HTTPS (e.g., Cloudflare Tunnel or ngrok), paste `https://<your-tunnel>/api/whatsapp/webhook/` + `WHATSAPP_VERIFY_TOKEN` into Meta App Dashboard, and message your Meta test number from an allowlisted phone.
