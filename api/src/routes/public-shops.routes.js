'use strict';
const express = require('express');
const rateLimit = require('express-rate-limit');
const db = require('../db');

const router = express.Router();
const wrap = fn => (req, res, next) => Promise.resolve(fn(req, res)).catch(next);
router.use(rateLimit({ windowMs: 60_000, max: 60, standardHeaders: true, legacyHeaders: false }));

// These routes expose only explicitly published shop-profile fields. Ledger,
// owner-phone, customer, and transaction data are never selected here.
router.get('/', wrap(async (req, res) => {
  const query = typeof req.query.q === 'string' ? req.query.q.trim().slice(0, 80) : '';
  const { rows } = await db.query(
    `SELECT slug,display_name,description,address,public_phone
     FROM shop_profiles WHERE published=true AND
       ($1='' OR lower(display_name) LIKE '%' || lower($1) || '%' OR lower(address) LIKE '%' || lower($1) || '%')
     ORDER BY display_name LIMIT 50`, [query]
  );
  res.set('Cache-Control', 'public, max-age=60');
  res.json(rows);
}));

router.get('/:slug', wrap(async (req, res) => {
  const { rows } = await db.query(
    `SELECT slug,display_name,description,address,public_phone
     FROM shop_profiles WHERE published=true AND slug=$1 LIMIT 1`, [req.params.slug]
  );
  if (!rows[0]) return res.status(404).json({ error: 'shop not found' });
  res.set('Cache-Control', 'public, max-age=60');
  res.json(rows[0]);
}));

module.exports = router;
