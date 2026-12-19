# Paytm Khata · Three minutes at the counter

**Theme** — Conversations, not screens

Start Rehearse.cmd on Windows or run `npm ci --include=dev` then `npm run rehearse` from api. Open http://127.0.0.1:4180 in Chrome. Keep the terminal open. Rehearsal is in memory. Restart it and sign in again for a fresh shop. Install before travelling. Use fictional data only.

### 0:00 · Ask the panel
“Ravi pays ₹1,000 by QR. How much did I sell today?” Open **Try the demo shop** and **Receipts**. Point out the disabled pending payment. Open successful **QR-1042**.

### 0:25 · Let a judge pick a language
Change the header language while the original sample is in place. Use **Speak**, or **Suggest split** on the sample if the room is noisy.

| Language | Example |
|---|---|
| Telugu | రవి మూడు వందలు సరుకులకు, ఏడు వందలు పాత బాకీకి |
| Hindi | रवि तीन सौ सामान, सात सौ पुराना उधार |
| English | Ravi paid 1000, 300 for groceries, rest old balance |

### 1:00 · Show the safeguard
Type “Ravi 300” and ask for a split. Choose **New sale**. Change 300 to 350 and watch the repayment fall to 650. Change it back. Select Sita to demonstrate that a ₹700 repayment cannot be credited against ₹300 due. Choose Ravi, confirm and open Customers to verify ₹800 due.

### 2:00 · Close the shop
Under Receipts choose **Reconcile today’s sales** and **Try a sample day**. The fictional register is deliberately ₹800 higher than accounted sales. A discrepancy alone does not tell us why. Assume a paper bill independently confirms an omitted ₹800 credit sale to Anil. Choose **Review a missing credit sale**, enter Anil and save. Show **Books match**. Return to the posted receipt to show the reversal option.

### 2:45 · Close the pitch
“Give us 60 shops and 30 days. We continue only if voice lifts correct posting within a minute by at least 15 percentage points.”

## What is real
The app runs the repository’s authenticated shop API, ledger, migrations and audit trail. A small local nearest-neighbour text classifier compares character trigrams of the spoken or typed portion with labeled sale and repayment phrases. It suggests one or both portions of a selected receipt. Unknown phrases require manual editing. It does not understand arbitrary language. Review every split. Recognition uses the existing browser speech engine or configured Whisper service. Browser speech may send audio to a vendor and may need internet.

Receipt data is seeded or manually entered. There is no payment provider verification, bank access, invoice OCR or movement of funds. Use one shop-unique reference per mixed receipt. Only receipts with a positive repayment can be posted here. Do not also log that repayment under Speak. Day close is a calculator with independent register and collection inputs, not an automatic bank reconciliation. It assumes same-day entries and no refunds or advances.

## Tests
Run `npm test` in api. Existing integration tests require a test DATABASE_URL or BOLI_LOCAL=test with DATABASE_URL=embedded. The new receipt suite always uses an isolated in-memory database. The optional test/desk.cjs browser check requires Playwright and Chrome.
