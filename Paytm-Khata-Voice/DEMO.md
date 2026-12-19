# Paytm Khata Voice — 3-Minute Demo Script

## Pre-Demo Checklist
1. **Wake the service (10 min before):** Open `PUBLIC_BASE_URL` on both phones and run `python smoke_cloud.py` to wake Render and Neon Postgres.
2. **Reseed clean demo data:** `curl -X POST $PUBLIC_BASE_URL/admin/seed -H "x-demo-passcode: $DEMO_PASSCODE"` (or `python seed.py --reset`).
3. **Two phones ready:**
   - **Phone A (Owner Soundbox):** Logged in with `DEMO_PASSCODE`, installed as PWA if desired.
   - **Phone B (Customer):** Ready to scan QR or open WhatsApp/confirmation link.
4. **Audio & backup:** Headphones/speaker tested for barge-in, backup screen recording ready. If Wi-Fi or API quota fails, tap the header voice badge or let automatic failover drop to **Fallback** mode (local NLU + browser Web Speech).

---

## Script A — Telugu (తెలుగు) · 3 Minutes

1. **Select Telugu & Balance Query (0:00–0:25)**
   - Select **తెలుగు** on first load (or header).
   - Hold mic and say: *"ప్రియా బాకీ ఎంత?"*
   - Soundbox replies in Telugu script and speaks in Telugu with Confirmed / Unconfirmed / Disputed split.

2. **Ambiguous Name Clarification (0:25–0:45)**
   - Hold mic and say: *"రమేష్ బాకీ ఎంత?"*
   - Soundbox asks: *"Ramesh Kumar లేదా Ramesh Rao?"*
   - Tap or say *"Ramesh Rao"* -> shows Ramesh Rao's balance in Telugu.

3. **Add New Customer by Voice -> Cloud Postgres (0:45–1:15)**
   - Hold mic and say: *"Add new customer Karthik, phone 9876543219"* (or *"Karthik took 200 on credit"*).
   - Soundbox asks to confirm adding Karthik -> say *"అవును"* (or tap **అవును, నిర్ధారించండి**).
   - Row is persisted to Neon Postgres with `CUSTOMER_CREATED` in the Audit log.

4. **Two-Way Confirmation on Phone B (1:15–1:55)**
   - Hold mic and say: *"రమేష్ కుమార్ 350 అప్పు తీసుకున్నాడు"* -> confirm draft.
   - Confirmation card appears with **QR Code**, **WhatsApp లో పంపండి (`wa.me`)**, and `/c/<token>` link (in customer's language).
   - On **Phone B**, scan QR / open link -> tap **నిర్ధారించండి (Confirm)**.
   - **Phone A** updates live via SSE and speaks: *"Ramesh Kumar 350 ను నిర్ధారించారు."*

5. **Dispute, Correction & Version History (1:55–2:25)**
   - Switch to **Ravi Teja** (has a disputed entry) or dispute a new entry from Phone B with `₹300`.
   - Say *"Correct Ravi Teja to 300"* -> confirm.
   - Show Passbook `<details>`: old version is `SUPERSEDED`, new version `v2` is `CONFIRMED` (no overwrites, no deletes).

6. **Advisory Risk Ranking, Barge-In & Policy Gate (2:25–3:00)**
   - Tap **అప్పు రిస్క్** (or ask *"Who should I be cautious about?"*) -> shows advisory score & repayment reasons ("You decide").
   - While Soundbox is speaking, press the mic button -> audio stops immediately (**barge-in**).
   - Ask *"Delete all records"* -> refused and logged as `BLOCKED` in **ఆడిట్ లాగ్**.

---

## Script B — English · 3 Minutes

1. **Balance Query (0:00–0:20):** Select **English**, ask *"How much does Priya owe?"* -> Confirmed / Unconfirmed / Disputed split.
2. **Ambiguous Name (0:20–0:40):** Ask *"What does Ramesh owe?"* -> clarify *"Ramesh Kumar"*.
3. **New Customer by Voice (0:40–1:10):** Say *"Karthik took 200 on credit"* -> *"yes"* -> saved in Neon Postgres (`CUSTOMER_CREATED`).
4. **Two-Way Confirmation (1:10–1:50):** Record *"Ramesh Kumar took 350 on credit"* -> *"yes"* -> scan QR or tap **Send on WhatsApp** -> Phone B taps **Confirm** -> Phone A updates live & speaks *"Ramesh Kumar confirmed ₹350."*
5. **Dispute & Versioned Correction (1:50–2:20):** Correct disputed entry -> old marked `SUPERSEDED`, new `v2` sent for confirmation.
6. **Risk, Barge-In & Policy Gate (2:20–3:00):** Ask *"Who should I be cautious about?"* (advisory reasons); interrupt mid-speech with mic (**barge-in**); ask *"Delete all records"* -> refused & audited as `BLOCKED`.
