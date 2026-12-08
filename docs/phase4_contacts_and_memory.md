# Phase 4: Contact Management, Memory Isolation & Admin APIs

## 1. Database Models & Indexes
All four Phase 4 tables live in `backend/app/models/entities.py` and are managed by Alembic migrations (`b4fa791e8ceb_initial_schema.py` and `ba21817c65a7_add_memory_and_conversation_indexes.py`):

- **`contacts`** (`Contact`): `id`, `whatsapp_number` (unique, indexed), `name`, `first_greeting_sent`, `language_preference`, `created_at`, `updated_at`
- **`conversations`** (`Conversation`): `id`, `contact_id` (FK -> `contacts.id`), `created_at`, `updated_at`, composite index `(contact_id, updated_at)`
- **`messages`** (`Message`): `id`, `conversation_id` (FK -> `conversations.id`), `sender`, `message_text`, `timestamp`, `status`, `external_message_id` (unique, indexed), composite index `(conversation_id, timestamp)`
- **`contact_memories`** (`ContactMemory`): `id`, `contact_id` (FK -> `contacts.id`), `memory_key`, `memory_value`, `created_at`, `updated_at`, unique constraint `(contact_id, memory_key)`, composite index `(contact_id, updated_at)`

## 2. Isolation & Privacy Guarantees
- Every query for recent messages (`ContactService.get_recent_messages`) joins `conversations` and filters by `Conversation.contact_id == contact_id`.
- Every memory read/edit/delete (`MemoryService.*_scoped`) filters by both `ContactMemory.contact_id == contact_id` and `ContactMemory.id == memory_id`.
- `validate_safe_memory()` blocks sensitive keys (`password`, `pin`, `otp`, `nid`, `passport`, `card`, `token`, etc.) and sensitive value patterns (13–19 digit card/account numbers, API tokens, explicit password/OTP declarations) from both automatic extraction and owner manual entry.

## 3. Authenticated Owner APIs
All `/api/admin/contacts*` endpoints require `Authorization: Bearer <token>` obtained from `POST /api/admin/auth/login` (fail-closed if `ADMIN_USERNAME`, `ADMIN_PASSWORD_HASH`, or `ADMIN_JWT_SECRET` is unset in `.env`).

| Method | Path | Description |
| :--- | :--- | :--- |
| `POST` | `/api/admin/auth/login` | Authenticate owner and receive HS256 Bearer token |
| `GET` | `/api/admin/contacts` | List or search contacts (`?search=&limit=&offset=`) |
| `GET` | `/api/admin/contacts/{contact_id}` | View single contact profile |
| `GET` | `/api/admin/contacts/{contact_id}/messages` | View chronological messages for one contact |
| `GET` | `/api/admin/contacts/{contact_id}/memories` | List long-term memories for one contact |
| `POST` | `/api/admin/contacts/{contact_id}/memories` | Create/upsert a safe memory (writes `AuditLog`) |
| `PUT` | `/api/admin/contacts/{contact_id}/memories/{memory_id}` | Edit a scoped memory (writes `AuditLog`) |
| `DELETE` | `/api/admin/contacts/{contact_id}/memories/{memory_id}` | Delete a scoped memory (writes `AuditLog`) |
