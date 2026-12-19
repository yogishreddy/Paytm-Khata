'use strict';
const express = require('express');
const rateLimit = require('express-rate-limit');
const db = require('../db');

const router = express.Router();
const wrap = fn => (req, res, next) => Promise.resolve(fn(req, res)).catch(next);
router.use(rateLimit({ windowMs: 60_000, max: 60, standardHeaders: true, legacyHeaders: false }));

// The public demo has no pre-seeded shop because its database is ephemeral.
// Create one clearly marked showcase profile once per process so /user is
// useful before a visitor starts a merchant demo session.
async function ensureDemoShowcase() {
  if (!process.env.PUBLIC_DEMO) return;
  await db.withTx(async (client) => {
    const shop = (await client.query(
      `INSERT INTO shops (name,owner_phone) VALUES ($1,$2)
       ON CONFLICT (owner_phone) DO UPDATE SET name=EXCLUDED.name RETURNING id`,
      ['Demo Kirana Store', 'public-demo-showcase']
    )).rows[0];
    await client.query(
      `INSERT INTO shop_profiles (shop_id,slug,display_name,description,address,public_phone,published,updated_at)
       VALUES ($1,$2,$3,$4,$5,NULL,true,now())
       ON CONFLICT (shop_id) DO UPDATE SET published=true,updated_at=now()`,
      [shop.id, 'demo-kirana-store', 'Demo Kirana Store',
        'A sample neighborhood shop profile. This listing uses fictional demo data.', 'Demo location']
    );
  });
}

// These routes expose only explicitly published shop-profile fields. Ledger,
// owner-phone, customer, and transaction data are never selected here.
router.get('/', wrap(async (req, res) => {
  await ensureDemoShowcase();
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
  await ensureDemoShowcase();
  const { rows } = await db.query(
    `SELECT slug,display_name,description,address,public_phone
     FROM shop_profiles WHERE published=true AND slug=$1 LIMIT 1`, [req.params.slug]
  );
  if (!rows[0]) return res.status(404).json({ error: 'shop not found' });
  res.set('Cache-Control', 'public, max-age=60');
  res.json(rows[0]);
}));

module.exports = router;
