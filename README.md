# Paytm Khata

**Live Demos:**

- Merchant Workspace: https://paytm-khata.onrender.com/
- Customer Shop Directory: https://paytm-khata.onrender.com/user

Fictional data only · Select **Try the demo shop** and open **QR-1042**.

The two paths have different roles. `/` is the merchant workspace for customer records, balances, receipts, and approvals. `/user` is a public shop directory; customers can search published shops and open `/user/:shopSlug`. A shop appears only after its owner opts in from **Summary → Customer-facing shop profile**. The public endpoints return only the profile fields the shop owner chose to share; they never expose customer or ledger data.

**One QR payment, two entries.** A shopkeeper says how much of Ravi’s ₹1,000 payment covered groceries. Khata separates ₹300 of sales from ₹700 of old dues and shows Ravi’s balance falling from ₹1,500 to ₹800. The merchant must confirm before anything is posted.

[One-page pitch](pitch/Khata-Split.pdf) · [Case study](CASE-STUDY.md) · [Three-minute walkthrough](DEMO.md)

## Start the Bengaluru demo

Use Node.js 22+ and Chrome. On Windows double-click **Rehearse.cmd**. On other systems run the following from the repository root.

```sh
cd api
npm ci --include=dev
npm run rehearse
```

Open http://127.0.0.1:4180 → **Try the demo shop** → **QR-1042**. Switch between Telugu, Hindi and English before editing the sample. Tap **Suggest split** or speak with the microphone. Try “Ravi 300” to get a follow-up question. Restart rehearsal for a fresh ledger. Use `npm run demo` instead to keep records locally between sessions.

The browser may send audio to a speech service. Use fictional data only. Typed splits work without internet once installed. There is no live Paytm connection. Demo OTPs are exposed. Keep the demo on localhost.

## What powers it

A local nearest-neighbour classifier matches phrases to sale and repayment categories. The API checks amounts in paise, locks the receipt and customer, and saves both portions in one database transaction. A partial unique index guards against duplicate posting. Look in [split.js](api/src/split.js) and [receipts.routes.js](api/src/routes/receipts.routes.js).

Voice, manual, and settle-up entries now stop at a merchant review step. The review shows the customer, entry type, amount, current balance, and projected balance. The API rechecks that balance while locking the customer; a stale review must be refreshed. Approval requests carry an idempotency key so retrying after a lost response cannot create a second entry. Voids name the exact entry and show the resulting balance before approval.

Run `npm test` from api for parser and receipt tests. For all integration tests set BOLI_LOCAL=test and DATABASE_URL=embedded. Run `npm run test:mobile` with Chrome installed.

## Credits

Yogish Reddy Dwarampuid and Bobby Nandigam. Based on [Bobby Nandigam’s BoliLedger](https://github.com/bobby-nandigam/BoliLedger) under the [MIT license](LICENSE). The earlier ledger deck and video cover the original product. Use the one-page pitch above for the receipt demo.

## Architecture

- **Merchant side (`/`)** — authenticated shop workspace for customer records and
  ledger actions. Shop owners control whether their public profile is listed.
- **Customer side (`/user`)** — read-only directory and public shop profiles.
  Profile data is opt-in and stored separately from customer and transaction
  records. `GET /api/public/shops` and `GET /api/public/shops/:slug` return only
  published profile fields; profile editing requires the merchant session.

```
┌────────────┐     /api/*      ┌───────────────┐      SQL      ┌──────────────┐
│   web       │ ─────────────▶ │   api          │ ───────────▶ │   db          │
│ nginx + PWA │  reverse-proxy │ Node/Express   │   pg pool    │ PostgreSQL 16 │
│ SPA shell   │ ◀───────────── │ REST + NLU     │ ◀─────────── │ migrations +  │
└────────────┘                 │ JWT auth, RBAC │               │ seed on boot  │
  :8080                         └───────────────┘              └──────────────┘
```

- **web** — mobile-first SPA (vanilla, no build), installable **PWA** with an
  offline app shell (service worker). Web Speech API for live speech-in and
  spoken replies; light/dark theme; custom SVG icon set.
- **api** — Node 20 + Express, layered (`config / db / auth / services /
  routes`). Owns all business logic and the NLU. **Phone-OTP → JWT** sessions,
  **multi-tenant** (every row scoped to a shop), helmet, rate-limited auth,
  pino logging, input validation, graceful shutdown, liveness + readiness.
- **db** — PostgreSQL 16. **Versioned migrations** run on boot (tracked in
  `schema_migrations`); an idempotent **demo shop** is seeded on first start.

### Real-world decisions
- **Multi-tenant**: data is isolated per shop; the JWT carries `shopId` and
  every query is scoped to it.
- **Audit-safe money**: transactions are immutable and **voided**, never hard
  deleted, so the financial trail is preserved. Balances exclude voided rows.
- **Reminders with consent**: a per-customer consent flag gates reminders; the
  API returns a templated, multilingual message and a **WhatsApp `wa.me`** deep
  link (no paid SMS gateway required).

## Run it

```bash
cd ~/Paytm-Khata
cp .env.example .env     # optional — defaults work
docker compose up --build
```

Open **http://localhost:8080** in **Chrome**. On the login screen tap
**“Try the demo shop”** (the demo OTP is auto-filled), or enter any 10-digit
number — in demo mode the code is shown on screen. Allow the mic when prompted.

Reset everything (including data): `docker compose down -v`.

## Voice commands (tap the mic, pick a language top-right)

| You say | Result |
|---|---|
| "Ramesh took groceries worth 350 rupees on credit today" | Confirm → save ₹350 credit |
| "Ramesh paid 200 rupees" | Review the ₹200 payment and balance impact, then approve |
| "How much does Ramesh owe me?" | Speaks his balance |
| "Ramesh ne 300 rupees udhaar liya" (Hindi) | Save a ₹300 credit |
| "Ramesh ki balance entha?" (Telugu) | Speaks his balance |
| "Who has pending payments?" | Lists everyone who owes |
| "That was wrong, delete it" | Review the exact latest entry, then approve void |

Tap any customer for their **ledger, consent toggle, WhatsApp reminder, and CSV
statement**.

## REST API (private routes require a Bearer token; public directory routes are read-only)

| Method | Path | Purpose |
|---|---|---|
| GET  | `/api/health` · `/api/ready` | Liveness · readiness |
| GET | `/api/public/shops?q=` · `/api/public/shops/:slug` | Public, read-only directory and published shop profile |
| POST | `/api/auth/request-otp` | Start phone login `{phone}` |
| POST | `/api/auth/verify-otp` | `{phone, code}` → JWT + shop |
| GET · PUT | `/api/shop-profile` | Read/update the authenticated shop's public profile and publish setting |
| GET  | `/api/customers` | Customers with live balances |
| POST | `/api/customers` | Add `{name, phone?}` |
| GET  | `/api/customers/:id` | Customer + their ledger |
| PATCH| `/api/customers/:id` | Update `{reminderConsent?, phone?}` |
| GET  | `/api/customers/:id/reminder?lang=` | Consented reminder + wa.me link |
| GET  | `/api/customers/:id/statement.csv` | CSV statement |
| GET  | `/api/transactions?limit=` | Recent transactions |
| GET  | `/api/transactions/latest-active` | Latest non-voided transaction for review |
| POST | `/api/transactions` | Record `{customerName, type, amount, note?}` |
| DELETE | `/api/transactions/:id` | Void an entry |
| POST | `/api/transactions/undo` | Void the most recent |
| POST | `/api/transactions/interpret` | **Core**: sentence → intent/draft/answer |
| GET  | `/api/summary` · `/api/trend?days=` | Today's totals · daily chart data |

## Tests

```bash
cd api && npm install
# NLU unit tests always run; API integration tests run when a DB is reachable:
DATABASE_URL=postgres://boli:boli_secret@localhost:5432/boliledger npm test
```
Covers: NLU (13 spec cases), auth gating, OTP login, multi-tenant scoping,
balance recompute, audit-safe void, reminder consent gate, validation, CSV.

## Production notes
- Set a strong `JWT_SECRET` and `EXPOSE_OTP=false`, then implement
  `sendOtp()` in `api/src/auth.js` with a real SMS provider (MSG91 / Gupshup /
  Twilio). Everything else is already provider-agnostic.
- Speech recognition uses the browser Web Speech API (Chrome routes audio to
  Google). The application server handles ledger data and NLU; swap the recognizer in
  `web/public/app.js` (`startListening`) for Whisper.cpp / Vosk to go fully
  offline.
