'use strict';
const express = require('express');
const db = require('../db');
const { httpError } = require('../auth');

const router = express.Router();
const wrap = fn => (req, res, next) => Promise.resolve(fn(req, res)).catch(next);
const RESERVED = new Set(['user', 'api', 'admin', 'login', 'assets', 'demo-kirana-store']);

router.get('/', wrap(async (req, res) => {
  const { rows } = await db.query(
    `SELECT coalesce(p.display_name,s.name) AS display_name,p.slug,p.description,p.address,p.public_phone,p.published
     FROM shops s LEFT JOIN shop_profiles p ON p.shop_id=s.id WHERE s.id=$1`, [req.shopId]
  );
  if (!rows[0]) throw httpError(404, 'shop not found');
  res.json({
    shopId: req.shopId, displayName: rows[0].display_name,
    slug: rows[0].slug || ('shop-' + req.shopId), description: rows[0].description || '',
    address: rows[0].address || '', publicPhone: rows[0].public_phone || '',
    published: Boolean(rows[0].published),
  });
}));

router.put('/', wrap(async (req, res) => {
  const body = req.body && typeof req.body === 'object' ? req.body : {};
  const displayName = typeof body.displayName === 'string' ? body.displayName.trim() : '';
  const slug = typeof body.slug === 'string' ? body.slug.trim().toLowerCase() : '';
  const description = typeof body.description === 'string' ? body.description.trim() : '';
  const address = typeof body.address === 'string' ? body.address.trim() : '';
  const publicPhone = typeof body.publicPhone === 'string' ? body.publicPhone.replace(/\D/g, '') : '';
  const published = body.published;
  if (!displayName || displayName.length > 100) throw httpError(400, 'Shop name must be between 1 and 100 characters.');
  if (!/^[a-z0-9](?:[a-z0-9-]{1,58}[a-z0-9])$/.test(slug) || RESERVED.has(slug)) throw httpError(400, 'Choose a shop link with 3–60 lowercase letters, numbers, or hyphens.');
  if (description.length > 500) throw httpError(400, 'Description must be 500 characters or fewer.');
  if (address.length > 200) throw httpError(400, 'Address must be 200 characters or fewer.');
  if (typeof body.published !== 'boolean') throw httpError(400, 'published must be true or false.');
  if (publicPhone && !/^\d{10}$/.test(publicPhone)) throw httpError(400, 'Enter a valid 10-digit public contact number.');
  const shop = await db.query('SELECT name FROM shops WHERE id=$1', [req.shopId]);
  if (!shop.rows[0]) throw httpError(404, 'shop not found');
  try {
    await db.query(
      `INSERT INTO shop_profiles (shop_id,slug,display_name,description,address,public_phone,published,updated_at)
       VALUES ($1,$2,$3,$4,$5,$6,$7,now())
       ON CONFLICT (shop_id) DO UPDATE SET slug=EXCLUDED.slug,display_name=EXCLUDED.display_name,
         description=EXCLUDED.description,address=EXCLUDED.address,public_phone=EXCLUDED.public_phone,
         published=EXCLUDED.published,updated_at=now()`,
      [req.shopId, slug, displayName, description, address, publicPhone || null, published]
    );
  } catch (error) {
    if (error.code === '23505' || String(error.code || '').startsWith('SQLITE_CONSTRAINT')) throw httpError(409, 'That shop link is already taken. Choose another.');
    throw error;
  }
  res.json({ shopId: req.shopId, displayName, slug, description, address, publicPhone, published });
}));

module.exports = router;
