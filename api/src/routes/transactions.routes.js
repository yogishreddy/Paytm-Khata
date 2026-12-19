'use strict';
const express = require('express');
const ledger = require('../services/ledger.service');
const { parse } = require('../nlu');
const { httpError } = require('../auth');
const db = require('../db');

const router = express.Router();
const wrap = (fn) => (req, res, next) => Promise.resolve(fn(req, res, next)).catch(next);

router.get('/', wrap(async (req, res) => {
  const limit = Math.min(Number(req.query.limit) || 50, 200);
  res.json(await ledger.recentTransactions(req.shopId, limit));
}));

router.get('/latest-active', wrap(async (req, res) => {
  res.json(await ledger.latestActiveTransaction(req.shopId));
}));

router.post('/', wrap(async (req, res) => {
  const name = typeof req.body.customerName === 'string' ? req.body.customerName.trim() : '';
  const type = req.body.type;
  const amount = Number(req.body.amount);
  if (!name) throw httpError(400, 'customerName is required');
  if (name.length > 100) throw httpError(400, 'customerName must be 100 characters or fewer');
  if (type !== 'credit' && type !== 'payment') throw httpError(400, 'type must be credit or payment');
  if (!/^\d{1,10}(?:\.\d{1,2})?$/.test(String(req.body.amount)) || !(amount > 0)) throw httpError(400, 'Enter a valid amount with up to 2 decimal places');
  if (req.body.expectedBalance !== undefined &&
      (typeof req.body.expectedBalance !== 'number' || !Number.isFinite(req.body.expectedBalance) || Math.abs(req.body.expectedBalance) > 9999999999.99)) {
    throw httpError(400, 'expectedBalance must be a valid reviewed balance');
  }
  const idempotencyKey = req.get('Idempotency-Key');
  if (idempotencyKey && !/^[a-zA-Z0-9._:-]{8,128}$/.test(idempotencyKey)) throw httpError(400, 'Invalid Idempotency-Key');
  if (req.body.note !== undefined && (typeof req.body.note !== 'string' || req.body.note.length > 500)) throw httpError(400, 'note must be 500 characters or fewer');
  const result = await ledger.addTransaction(req.shopId, {
    customerName: name, type, amount, note: req.body.note,
    expectedBalance: req.body.expectedBalance, idempotencyKey,
  });
  res.status(result.duplicate ? 200 : 201).json(result);
}));

// Void a specific entry (kept for audit, excluded from balances).
router.delete('/:id', wrap(async (req, res) => {
  const voided = await ledger.voidTransaction(req.shopId, Number(req.params.id));
  if (!voided) throw httpError(404, 'transaction not found or already voided');
  res.json({ voided });
}));

router.post('/undo', wrap(async (req, res) => {
  const voided = await ledger.voidLast(req.shopId);
  if (!voided) throw httpError(404, 'nothing to undo');
  res.json({ voided });
}));

// Voice core: interpret a sentence against this shop's live data.
router.post('/interpret', wrap(async (req, res) => {
  const text = (req.body.text || '').trim();
  if (!text) throw httpError(400, 'text is required');
  const names = (await db.query('SELECT name FROM customers WHERE shop_id = $1', [req.shopId])).rows.map((r) => r.name);
  const r = parse(text, names);

  if (r.intent === 'DELETE_LAST') return res.json({ intent: r.intent, raw: r.raw });

  if (r.intent === 'QUERY_PENDING') {
    const pending = (await ledger.listCustomers(req.shopId)).filter((c) => c.balance > 0);
    return res.json({ intent: r.intent, answer: { pending }, raw: r.raw });
  }

  if (r.intent === 'QUERY_BALANCE') {
    if (!r.customerName) return res.json({ intent: r.intent, needs: ['name'], raw: r.raw });
    const bal = await ledger.getCustomerByName(req.shopId, r.customerName);
    return res.json({
      intent: r.intent,
      answer: bal ? { name: bal.name, balance: bal.balance, known: true } : { name: r.customerName, known: false },
      raw: r.raw,
    });
  }

  // SETTLE: resolve to a full-balance payment the user can confirm.
  if (r.intent === 'SETTLE') {
    if (!r.customerName) return res.json({ intent: r.intent, needs: ['name'], raw: r.raw });
    const existing = await ledger.getCustomerByName(req.shopId, r.customerName);
    if (!existing) return res.json({ intent: 'QUERY_BALANCE', answer: { name: r.customerName, known: false }, raw: r.raw });
    if (existing.balance <= 0) return res.json({ intent: 'SETTLED_NONE', answer: { name: existing.name, balance: existing.balance }, raw: r.raw });
    return res.json({ intent: 'ADD_PAYMENT', draft: { customerName: existing.name, amount: existing.balance, type: 'payment', isNew: false, settle: true }, raw: r.raw });
  }

  if (r.intent === 'ADD_CREDIT' || r.intent === 'ADD_PAYMENT') {
    const needs = r.needs.filter((n) => n === 'amount' || n === 'name');
    if (needs.length) return res.json({ intent: r.intent, needs, raw: r.raw });
    const existing = await ledger.getCustomerByName(req.shopId, r.customerName);
    return res.json({
      intent: r.intent,
      draft: {
        customerName: existing ? existing.name : r.customerName,
        amount: r.amount,
        type: r.intent === 'ADD_CREDIT' ? 'credit' : 'payment',
        isNew: !existing,
      },
      raw: r.raw,
    });
  }

  res.json({ intent: 'UNKNOWN', raw: r.raw });
}));

module.exports = router;
