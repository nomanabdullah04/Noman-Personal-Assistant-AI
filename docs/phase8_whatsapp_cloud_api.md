# Phase 8: Official WhatsApp Business Platform / Cloud API Setup

This project uses **only** the official Meta WhatsApp Business Platform / Cloud API (`https://graph.facebook.com/{version}/{phone_number_id}/messages`). Unofficial WhatsApp Web automation or reverse-engineered libraries are never used.

## 1. Onboarding, Test Number & Business App Coexistence
1. **Create a Meta Developer App** at [Meta for Developers](https://developers.facebook.com/) (Business type) and add the **WhatsApp** product.
2. **Start with the Official Test Number:** Under **WhatsApp → API Setup**, Meta provides:
   - A temporary **Test Phone Number** and **Phone Number ID** (`WHATSAPP_PHONE_NUMBER_ID`).
   - A **Temporary Access Token** (expires after 24 hours).
   - A **To** recipient allowlist—add and OTP-verify your own WhatsApp number so you can send/receive test messages.
3. **Permanent Access Token (for ongoing testing/production):** Create a **System User** in Meta Business Settings with `whatsapp_business_messaging` and `whatsapp_business_management` permissions and generate a permanent token (`WHATSAPP_ACCESS_TOKEN` in `.env`).
4. **Using an Existing Personal/Business Number & Coexistence:**
   - Standard Cloud API registration disconnects a number from the regular WhatsApp mobile app.
   - Meta's **WhatsApp Business App Coexistence** (via Embedded Signup v4/v5 and WhatsApp Business app >= `2.24.17`, typically gated to Solution Partners / Tech Providers) allows a Business App number to connect to Cloud API while staying active on the mobile app, syncing via `history`, `smb_app_state_sync`, and `smb_message_echoes`.
   - Always begin with Meta's **test number** before migrating any personal number.

## 2. Webhook Verification & Security
- **`GET /api/whatsapp/webhook/`**: Meta sends `hub.mode=subscribe`, `hub.verify_token`, and `hub.challenge`. The backend verifies `hub.verify_token` against `WHATSAPP_VERIFY_TOKEN` using `hmac.compare_digest` and returns `hub.challenge` as plain text (`200`), or fails closed (`403`).
- **`POST /api/whatsapp/webhook/`**: Every event from Meta includes `X-Hub-Signature-256: sha256=<hex>`. The backend computes HMAC-SHA256 over the **raw request bytes** using `WHATSAPP_APP_SECRET` (`App Secret` in Meta App Settings → Basic) and fails closed (`403`) on mismatch.

## 3. Messaging Rules (24-Hour Window & Templates)
- **24-Hour Customer Service Window:** When a user messages you, a 24-hour window opens where free-form text replies are allowed.
- **Outside 24 Hours:** Free-form messages fail (Graph API error `131047`). Proactive or post-24h messages require **pre-approved Message Templates** and user opt-in.
