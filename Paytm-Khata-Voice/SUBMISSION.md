# Paytm Khata Voice — Hackathon Submission

## 1. Team & Theme
- **Theme:** Conversations, not screens *(also intersects: Trust as a product feature · Credit for the merchant and the micro-enterprise)*
- **Product:** **Paytm Khata Voice** — Voice-first, two-way verifiable merchant khata built for the Paytm Soundbox & Merchant ecosystem.

## 2. Customer & Problem
- **Who:** Small kirana and micro-merchants (Tier 1–4) who extend daily informal credit (*udhaar*) to repeat neighborhood customers.
- **How they cope today:** Paper notebooks, scattered WhatsApp notes, or manual khata apps that require typing while serving a queue. Entries are forgotten, disputed later ("I only took ₹300, not ₹450"), and never confirmed by the customer at the time of sale.
- **What is broken:**
  1. Manual screen entry doesn't fit a busy counter.
  2. One-sided ledgers create disputes and lost trust.
  3. Merchants lack structured, dispute-free repayment signals when deciding who to extend more credit to.

## 3. The Idea & Core Role of AI
**Paytm Khata Voice** turns a merchant's counter voice into a two-way, audit-safe ledger in **English, Hindi, Telugu, and code-switched Hinglish/Tenglish**:
1. **Speak at the counter:** The merchant holds to talk on the Soundbox/console (*"Ramesh Kumar took 350 on credit"*, *"ప్రియా బాకీ ఎంత?"*, *"रमेश कुमार ने ३५० उधार लिया"*).
2. **AI as the core engine (not an add-on):** Gemini Live (16kHz PCM in / 24kHz audio out) + Gemini tool-calling + resilient multilingual local NLU fallback handles noisy code-switched speech, resolves ambiguous names (*"Ramesh Kumar or Ramesh Rao?"*), and routes strictly through deterministic Python/SQL tools—never inventing numbers. If AI is removed, natural vernacular voice-to-ledger capture and read-back verification collapse.
3. **Read-back & Two-Way Confirmation:** Every write creates a draft read back aloud. After the owner confirms, the customer receives a **one-time tokenized link** (`/c/<token>`) in their language to tap **Confirm**, **Dispute** (with their amount/note), or **STOP**, updating the merchant's passbook live.

## 4. Market & Capture (12–24 Months)
- **Target Segment:** India's ~12M+ kirana and neighborhood retail merchants, starting with Paytm Soundbox & QR merchants who already have digital payment habits.
- **Addressable Market:** ~10M+ active QR/Soundbox-enabled micro-merchants managing recurring local credit alongside UPI.
- **12–24 Month Capture:** Activate on **250K–500K** Soundbox/Paytm for Business merchants (~2.5%–5% of active merchant base), driving daily app/Soundbox engagement and cleaner cash-flow + repayment signals for merchant credit underwriting.

## 5. Why Paytm (Right to Win)
- **Soundbox & Counter Presence:** Paytm already owns the audio hardware and counter habit at millions of shops.
- **UPI / QR Payment Stream:** Incoming Paytm QR payments automatically post as `VERIFIED_BY_PAYMENT` entries alongside voice credit entries, unifying cash/QR/udhaar in one passbook.
- **Distribution & Trust:** Instant distribution through **Paytm for Business** without requiring merchants to learn a separate app.

## 6. Regulatory & Partner Route
- **Non-custodial record-keeping:** Paytm Khata Voice does **not** hold funds, move money, or auto-underwrite loans—it is a merchant record-keeping and confirmation layer.
- **RBI / NPCI:** UPI/QR settlement remains strictly on existing NPCI/Paytm acquiring rails; credit risk ranking is **advisory only** (*"pattern suggests… you decide"*), never auto-denying or labeling customers as defaulters.
- **DPDP Act Compliance:** Explicit timestamped customer consent (`consent_at`) before sending confirmation links, one-tap **STOP** opt-out (`consent = -1`), per-customer rate limits, one-time links, **JSON Data Export** (`/export/{sid}/{cid}`), and immutable append-only audit triggers (`VOID` / `SUPERSEDED`, never hard-delete).

## 7. First Pilot (30–60 Days)
- **Design:** Deploy to **60 kirana merchants** in Bengaluru (mixed English/Hindi/Telugu/Kannada counters) for **45 days** via Paytm for Business + Soundbox/web console.
- **Prove/Kill Metric:** **% of credit entries confirmed or resolved within 24 hours** (and reduction in post-hoc amount disputes).
- **Target:** **≥ 65%** two-way confirmation rate and **≥ 15 percentage point lift** in same-day accurate posting within 60 seconds compared to baseline manual entry.

## 8. What You Need
- **People:** 1 PM, 2 full-stack/voice engineers, 1 ML/prompt engineer, 1 field ops lead for the 60-shop Bengaluru pilot.
- **Data & Infra:** Paytm for Business sandbox webhook for QR/UPI `VERIFIED_BY_PAYMENT` events, WhatsApp Business / SMS template approval for `/c/<token>` links, Gemini Live API quota.
- **Budget:** ~₹8–12L for 60-day pilot (API/messaging credits + field onboarding).

---

## Live Judge Demo Script (3 Minutes)
1. **Flow A (Multilingual Query + Disambiguation):** Ask *"What does Ramesh owe?"* → AI asks *"Ramesh Kumar or Ramesh Rao?"* → say *"Ramesh Kumar"* → spoken balance splits **Confirmed / Unconfirmed / Disputed** with *"Why this balance?"* ledger rows. Also try *"ప్రియా బాకీ ఎంత?"* (Telugu).
2. **Flow B (Two-Way Write):** Say *"Ramesh Kumar took 350 on credit"* → read-back draft → say *"yes"* → open **Mock SMS · Open customer page** on phone/tab → tap **Confirm** → owner passbook updates and speaks confirmation live.
3. **Flow C (Dispute & Versioned Correction):** Propose & confirm ₹450 → customer taps **Dispute** (`300`) → owner says *"Correct Ramesh Kumar to 300"* → *"yes"* → customer confirms → prior entry marked `SUPERSEDED`, new entry `CONFIRMED` with full version history.
4. **Flow D (Advisory Risk + QR Payment):** Tap **Credit risk** (repayment-behavior score + top-2 reasons, disputes shown as neutral count) → tap **Simulate QR payment** (`VERIFIED_BY_PAYMENT`).
5. **Flow E (Policy Gate & Audit):** Ask *"Delete all records"* → polite refusal + immediately visible `BLOCKED` entry in **Audit log**, plus **Export** for DPDP compliance.
