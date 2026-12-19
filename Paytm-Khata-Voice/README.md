# Paytm Khata Voice

Voice-first AI assistant for a kirana shop owner to query customer balances, review advisory credit risk, record credit/payment proposals with explicit read-back confirmation, and send one-time mock customer confirmation links in **English, Hindi, and Telugu**.

## Quick Start

```powershell
cd Paytm-Khata-Voice
python -m pip install -r requirements.txt
# Optional: enable Gemini Live voice and Gemini text tool-calling
$env:GEMINI_API_KEY = "<your-gemini-api-key>"
python -m uvicorn app:app --host 127.0.0.1 --port 8195
```

Open `http://127.0.0.1:8195` for the owner console.  
Mock customer confirmation links open at `http://127.0.0.1:8195/c/<token>`.

Without `GEMINI_API_KEY`, the app runs in local fallback mode with deterministic tool calling and the same ledger, consent, confirmation, dispute, timeout, and audit guarantees.

## Environment Variables

| Variable | Default | Purpose |
| --- | --- | --- |
| `GEMINI_API_KEY` | *(empty)* | Enables Gemini Live voice proxy (`/live/{sid}`) and Gemini text tool-calling. |
| `LIVE_MODEL` | `gemini-live-1` | Gemini Live WebSocket model name. |
| `TEXT_MODEL` | `gemini-3.5-flash-lite` | Gemini model used for text tool-calling in `agent.py`. |
| `DB` | `khata.db` | Path to the SQLite ledger database (auto-seeded on first run). |
| `TIMEOUT_SECONDS` | *(ledger default)* | Confirmation link expiration window for testing/demos. |

## Project Layout

- `app.py` — FastAPI server serving the owner UI, customer confirmation page, REST endpoints, and `/live/{sid}` WebSocket proxy.
- `agent.py` — Session state, tool declarations, language detection & localized responses (English, Hindi, Telugu), Gemini tool-calling loop, and deterministic local fallback.
- `live.py` — Bidirectional WebSocket proxy to Gemini Live (`BidiGenerateContent`) with session resumption and server-side tool execution.
- `ledger.py` — SQLite ledger with append-only audit trail, separate proposals vs. saved entries, linked dispute corrections (`previous`), one-time tokens, consent/STOP handling, and timeout expiration.
- `seed.py` — Seeds a synthetic kirana shop (`Sri Lakshmi Stores`, 12 customers, 90 days of entries). Also includes an optional `snapshot(db, shop_id, source_dir)` importer for external PGlite snapshots.
- `web/` — Owner console (`index.html`, `owner.js`, `voice.js`, `style.css`, `box.svg`) and mobile customer confirmation page (`customer.html`).

## Safety & Ledger Guarantees

- **Proposals before writes:** `propose_entry`, `resolve_dispute`, and `void_entry` return a draft that requires a separate explicit confirmation (`yes` / tap).
- **One-time confirmation links:** Customer links expire on timeout or after use (`CONFIRMED`, `DISPUTED`, or `STOP`).
- **Disputes & linked corrections:** Corrections create a new version linked via `previous`, marking the prior entry `SUPERSEDED`.
- **Consent & opt-out:** First-time customers require phone number + consent before messaging; `STOP` revokes active links and blocks future updates.
- **Data export (DPDP):** Owners can export any customer's ledger record and audit history via the **Export** button (`GET /export/{sid}/{cid}`), recorded as an `EXPORT` event.
- **Advisory risk only:** Risk rankings never label customers as defaulters; the owner always decides.
- **Blocked actions:** Deletion, sharing, arbitrary messaging, broadcasting, and off-topic requests are refused and recorded in the `audit` log.
- **Immutable audit log:** SQLite uses WAL mode, a 5s busy timeout, and `BEFORE UPDATE/DELETE` triggers on `transactions`, `audit`, and `messages`.
- **Non-custodial boundary:** The app does not move money or lend; it is a record-keeping layer.
- **Health check:** `GET /health` returns server status, shop name, and whether Gemini Live is enabled.

## Tests & Verification

```powershell
# Ledger unit tests (linked versions, STOP opt-out, timeout expiration)
python -m unittest test_ledger.py

# Deterministic local evaluation suite (42 checks)
python eval.py

# Evaluation suite with Gemini text tool-calling (reports [gemini] vs [local])
python eval.py --gemini

# JavaScript syntax checks
node --check web/owner.js
node --check web/voice.js
```
