'use strict';
const crypto = require('crypto');
const jwt = require('jsonwebtoken');
const db = require('./db');
const cfg = require('./config');
const log = require('./logger');

const E164 = /^[0-9]{10}$/; // Indian mobile numbers, 10 digits.

function normalizePhone(p) { return String(p || '').replace(/\D/g, '').slice(-10); }
function hashCode(phone, code) {
  return crypto.createHmac('sha256', cfg.jwtSecret).update(phone + ':' + code).digest('hex');
}

// Generate + store an OTP. In dev it is returned/logged; in prod, wire a real
// SMS provider here (Gupshup / MSG91 / Twilio) and keep exposeOtp=false.
async function requestOtp(rawPhone) {
  const phone = normalizePhone(rawPhone);
  if (!E164.test(phone)) throw httpError(400, 'Enter a valid 10-digit mobile number');
  const code = String(Math.floor(100000 + Math.random() * 900000));
  const expires = new Date(Date.now() + cfg.otpTtlSec * 1000);
  await db.query(
    `INSERT INTO otp_codes (phone, code_hash, expires_at, attempts) VALUES ($1,$2,$3,0)
     ON CONFLICT (phone) DO UPDATE SET code_hash = EXCLUDED.code_hash, expires_at = EXCLUDED.expires_at, attempts = 0`,
    [phone, hashCode(phone, code), expires]
  );
  await sendOtp(phone, code);
  return { phone, devCode: cfg.exposeOtp ? code : undefined };
}

// Placeholder delivery. Replace with a provider call in production.
async function sendOtp(phone, code) {
  if (cfg.exposeOtp) log.info(`OTP for ${phone}: ${code}`);
  // else: await smsProvider.send(phone, `Your Paytm Khata code is ${code}`);
}

async function verifyOtp(rawPhone, rawCode) {
  const phone = normalizePhone(rawPhone);
  const code = String(rawCode || '').trim();
  const { rows } = await db.query('SELECT code_hash, expires_at, attempts FROM otp_codes WHERE phone = $1', [phone]);
  const rec = rows[0];
  if (!rec) throw httpError(400, 'Request an OTP first');
  if (new Date(rec.expires_at) < new Date()) throw httpError(400, 'OTP expired, request a new one');
  if (rec.attempts >= 5) throw httpError(429, 'Too many attempts, request a new OTP');
  if (hashCode(phone, code) !== rec.code_hash) {
    await db.query('UPDATE otp_codes SET attempts = attempts + 1 WHERE phone = $1', [phone]);
    throw httpError(401, 'Incorrect code');
  }
  await db.query('DELETE FROM otp_codes WHERE phone = $1', [phone]);

  // Upsert the shop owned by this phone, then issue a session token.
  const shop = await db.withTx(async (c) => {
    const found = await c.query('SELECT id, name FROM shops WHERE owner_phone = $1', [phone]);
    if (found.rows[0]) return found.rows[0];
    return (await c.query('INSERT INTO shops (name, owner_phone) VALUES ($1,$2) RETURNING id, name', ['My Shop', phone])).rows[0];
  });
  const token = jwt.sign({ shopId: shop.id, phone }, cfg.jwtSecret, { expiresIn: cfg.jwtTtl });
  return { token, shop: { id: shop.id, name: shop.name, phone } };
}

// Express middleware: require a valid Bearer token; sets req.shopId / req.phone.
function requireAuth(req, res, next) {
  const h = req.headers.authorization || '';
  const token = h.startsWith('Bearer ') ? h.slice(7) : null;
  if (!token) return res.status(401).json({ error: 'authentication required' });
  try {
    const payload = jwt.verify(token, cfg.jwtSecret);
    req.shopId = payload.shopId;
    req.phone = payload.phone;
    next();
  } catch (e) {
    res.status(401).json({ error: 'invalid or expired session' });
  }
}

function httpError(status, message) { const e = new Error(message); e.status = status; return e; }

module.exports = { requestOtp, verifyOtp, requireAuth, normalizePhone, httpError };
