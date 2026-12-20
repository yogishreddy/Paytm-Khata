# Paytm Khata Voice

Voice-first AI khata for kirana shop owners, demoed as a Paytm Soundbox, supporting **Telugu (తెలుగు), Hindi (हिन्दी), and English**. Works across two phones over HTTPS: **Phone A** (Owner Soundbox PWA) and **Phone B** (Customer Confirmation Page via QR / `wa.me`).

## Architecture

```mermaid
flowchart LR
    Owner["Phone A: Owner PWA (Soundbox)"] -->|HTTPS / WSS / SSE| API["FastAPI App (Render)"]
    Customer["Phone B: Customer Page (/c/token)"] -->|HTTPS| API
    API -->|Tier 1: STT + TTS| Sarvam["Sarvam AI (Saaras + Bulbul)"]
    API -->|Tier 1/2: Text & Live| Gemini["Google Gemini API"]
    API -->|State & Immutable Ledger| DB["Neon Postgres (DATABASE_URL) / SQLite"]
    Owner -->|Free Click-to-Send| WA["WhatsApp wa.me + QR"]
    WA --> Customer
```

## Voice Pipeline & Automatic Failover

The active tier is shown live in the UI header (`VOICE_MODE`):

1. **Tier 1 (`sarvam`)**: Push-to-talk WAV -> `POST /voice/sarvam/{sid}` -> Sarvam STT (`saaras:v4`, codemix) -> Gemini text function-calling (`TEXT_MODEL`, with 1 retry + backoff on 429/5xx) -> Sarvam TTS (`bulbul:v4-flash`, 2-sentence cap, fixed-phrase cache) -> audio playback with running INR spend tracker.
2. **Tier 2 (`live`)**: Bidirectional WebSocket proxy (`/live/{sid}`) to Gemini Live (`BidiGenerateContent`) with session resumption.
3. **Tier 3 (`fallback`)**: Browser Web Speech STT/TTS + deterministic local NLU (`Session.local()`).

Pressing the mic button immediately stops any playing audio (**barge-in**). Any error, timeout, 429, or exhausted credits fails over automatically to the next tier without crashing.

## Quick Start (Local)

```powershell
cd Paytm-Khata-Voice
python -m pip install -r requirements.txt
python seed.py --reset
python -m uvicorn app:app --host 127.0.0.1 --port 8000
```

- Owner console: `http://127.0.0.1:8000/`
- Customer link: `http://127.0.0.1:8000/c/<token>`
- Cloud deployment guide: [DEPLOY.md](DEPLOY.md)
- 3-minute Telugu & English demo script: [DEMO.md](DEMO.md)

## Environment Variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `DATABASE_URL` | *(empty -> SQLite `khata.db`)* | Neon Postgres connection string (`postgresql://...`). |
| `GEMINI_API_KEY` | *(empty)* | Enables Gemini Live (`/live/{sid}`) and Gemini text tool-calling. |
| `SARVAM_API_KEY` | *(empty)* | Enables Sarvam STT/TTS (`/voice/sarvam/{sid}`). |
| `VOICE_MODE` | `live` | Primary voice tier (`sarvam`, `live`, or `fallback`). |
| `LIVE_MODEL` | `gemini-live-1` | Gemini Live WebSocket model name. |
| `TEXT_MODEL` | `gemini-3.5-flash-lite` | Gemini text tool-calling model name. |
| `DEMO_PASSCODE` | *(empty)* | Optional shop passcode protecting the owner console and `/admin/seed`. |
| `PUBLIC_BASE_URL` | *(request origin)* | Public HTTPS URL used for CORS and customer confirmation links/QR codes. |
| `TIMEOUT_SECONDS` | `86400` | Confirmation link expiration window (use `120` in live demos). |
| `AUTH_SECRET` | *(derived from passcode)* | Secret that signs login tokens. Set a long random value in production. |
| `TOKEN_TTL_SECONDS` | `43200` | How long a login token stays valid (12 hours). |
| `MAX_AUDIO_BYTES` | `2097152` | Largest voice upload accepted (2 MB). |

## API for mobile apps

Every JSON route is also served under `/api/v1` (for example `/api/v1/state/{sid}`). Full list: `/docs` or `/openapi.json`.

1. `POST /api/v1/auth/login` with `{"passcode": "..."}` returns `{"token": "...", "expires_in": 43200}`.
2. Send `Authorization: Bearer <token>` on every owner request. For the Gemini Live WebSocket, pass `?token=<token>`.
3. When a request returns 401, log in again.

The web app keeps using the same login through an HttpOnly cookie.

## Privacy, Consent & Ledger Guarantees

- **Purpose-limited messaging:** Confirmation links are strictly limited to entry confirmations (`PENDING_CONFIRMATION` -> `CONFIRMED` / `DISPUTED` / `UNCONFIRMED`). Silence/timeout never counts as consent.
- **Explicit consent & `STOP`:** First-time customers require phone number + consent before messaging; tapping `STOP` revokes active links and blocks future updates.
- **Data export & immutability:** Owners can export any customer's ledger and audit history (`GET /export/{sid}/{cid}`). `transactions`, `audit`, and `messages` are protected by `BEFORE UPDATE/DELETE` immutability triggers in both Postgres and SQLite.
- **Blocked actions:** Requests to delete records, share balances externally, or broadcast marketing are refused and logged as `BLOCKED`.
- **No real personal data:** `seed.py` generates synthetic demo data only.

## Known Limits

- **Advisory risk score:** The credit risk score is rule-based on repayment behavior only, **not validated on real kirana data**, and never labels customers as defaulters — the owner always decides.
- **Confirmation delivery:** Uses an in-app single-use link, QR code, and free `wa.me` click-to-send rather than a paid SMS/WhatsApp Business API integration.
- **Free-tier cold starts:** Render's free web service spins down after 15 minutes of inactivity (~60s cold start), and Neon's free Postgres scales to zero when idle. Use a `/health` pinger every 10 minutes before demos.
- **API quotas:** Gemini free-tier RPM/TPM and Sarvam free credits are limited; the app relies on automatic failover to Tier 3 (`fallback`) when exhausted.

## Tests & Verification

```powershell
python test_ledger.py
python test_api.py
python eval.py
python smoke_e2e.py
python smoke_cloud.py
node --check web/i18n.js
node --check web/owner.js
node --check web/voice.js
```
