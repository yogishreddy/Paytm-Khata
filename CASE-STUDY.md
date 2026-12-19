# Paytm Khata | The mixed-payment problem

**Bengaluru · Conversations, not screens**
Yogish Reddy Dwarampuid and Bobby Nandigam

## A ₹700 mistake that still balances at the bank

Consider a hypothetical kirana owner with a regular who owes ₹1,500. Ravi buys ₹300 of groceries and pays ₹1,000 by QR. The payment is correct. The owner still needs to decide what goes into the register and what comes off Ravi’s tab.

| How the owner records it | New sales | Ravi owes | Error |
|---|---:|---:|---|
| Everything as sales | ₹1,000 | ₹1,500 | Sales and dues each overstated by ₹700 |
| Everything as repayment | ₹0 | ₹500 | Sales and dues each understated by ₹300 |
| Confirmed split | ₹300 | ₹800 | Matches the example bill and ledger |

The same receipt supports all three stories. The merchant knows the missing detail. This is why we ask for one sentence instead of trying to predict the split from payment history.

**Evidence and gaps.** [Paytm Business Khata](https://business.paytm.com/business-khata) documents an existing digital ledger alongside Paytm’s merchant payment tools. That establishes the adjacent workflows. We have no merchant interviews or measured mixed-payment frequency yet. Before recruiting, observe a week of collections at ten consenting shops. Compare the bill, receipt and ledger with identifiers removed. Count mixed payments, delayed postings, corrections and seconds spent. If mixed payments are rare, revisit the segment before building an integration.

## Where AI earns its place

Speech recognition converts a merchant’s words into a transcript. The interpreter normalizes regional digits, supported number words and common name variants. A nearest-neighbour model compares character trigrams with labeled sale and debt phrases. This lets “300 groceries” and “700 old balance” produce the same draft. A low score or small margin triggers a question for a single unlabeled amount. Removing the classifier removes the automatic choice of which side to credit. Manual entry remains available for recovery.

The model never writes money. The server uses the selected receipt as the total, checks the current balance and prevents two active entries for one receipt. The merchant reviews the proposed balance. Reversals leave an audit trail. Try a pending receipt, a second submission, a stale balance and a repayment beyond the amount owed. The [integration suite](api/test/receipts.test.js) exercises those failures.

The prototype handles a limited vocabulary in Telugu, Hindi and English. Browser microphone accuracy in a busy store remains unmeasured. Evaluate consented, held-out speech separately by language, noise and code switching. Track wrong-customer drafts and clarification rates. Keep test examples out of the phrase bank.

## Market and economics

[Paytm’s March 2026 operating update](https://paytm.com/document/ir/financial-results/fy2025-26/Q4-FY-26-USD.pdf) reports 15.1 million merchant subscriptions including devices. A subscription can duplicate a shop. Start with this distribution proxy, then validate eligibility using deduplicated merchant records and a survey.

| Assumed eligible shops as a share of subscriptions | Eligible shops | Active after 12–24 months at 10% reach and 20% retention |
|---|---:|---:|
| 2% | 302,000 | 6,040 |
| 5% | 755,000 | 15,100 |
| 8% | 1,208,000 | 24,160 |

Define active as at least four confirmed mixed receipts in the last 30 days. The base case captures 2% of eligible shops. Paytm could surface the action directly after payment and recruit via existing merchant channels. Verify receipt access and ledger integration before promising either.

**Business case.** The bet is that fewer bookkeeping steps keep owners collecting on Paytm QR. No new transaction fee is assumed. At 15,100 active shops, an illustrative ₹10 monthly variable cost per shop would require ₹1.51 lakh in incremental monthly contribution before fixed costs. Compare observed speech, hosting and support costs to incremental retained merchant contribution in a longer holdout. Never count recovered principal as Paytm revenue.

## Operating boundaries

- Use synthetic records on stage. A live test requires Paytm approval for read-only successful receipt events and restricted, shop-specific bookkeeping writes. Confirm reversal and refund handling with the payment partner before production.
- Scope excludes lending, underwriting, wallet balances, transfers and automatic reminders. Obtain legal review of the precise workflow against RBI and NPCI requirements and partner agreements before a pilot.
- Review DPDP obligations for customer and merchant records with privacy counsel. Provide local-language notices, a documented basis for each use, permission for speech processing, withdrawal and deletion paths. Minimize customer identifiers. Require a reviewed speech service and no raw audio retention for pilot use. Consumer browser speech may process audio externally.
- Replace exposed demo OTPs, restrict access by shop and role, remove sensitive logs, and test data deletion before live use. Halt on cross-shop disclosure or an unexplained posting. Demo day close assumes no refunds or advances and cannot determine the cause of a gap.

## 30-day pilot decision

Recruit 60 Bengaluru stores with regular credit customers and recurring mixed payments. Stratify by language and receipt volume, then randomly assign 30 shops per arm. Give both arms the same receipt list, confirmation and correction tools. Enable voice interpretation in one arm. Use week one for baseline and training, then compare days 8–30.

**Primary outcome** = independently verified mixed receipts posted exactly once to the right customer for the correct amounts within 60 seconds of payment, divided by all sampled eligible receipts. Sample time blocks in advance. An observer records the intended split independently before viewing app output. Include skipped, late, duplicate and incorrect postings as failures. Average shop rates within each arm. Report the percentage-point difference and uncertainty across shops.

**Decision** — advance only at a lift of at least 15 percentage points. For example, 60% manual requires at least 75% voice. Treat sparse results as inconclusive and collect more evidence before scaling.

Ask for two engineers, one field researcher, a Paytm merchant product owner, privacy counsel and a reviewed speech partner. Proposed cap excluding staff is ₹50,000, split into ₹30,000 for shop participation, ₹15,000 for fieldwork and ₹5,000 for hosting and speech.
