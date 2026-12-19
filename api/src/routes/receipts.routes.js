'use strict';
const router = require('express').Router();
const db = require('../db');
const ledger = require('../services/ledger.service');
const { httpError } = require('../auth');
const { interpretSplit, paise } = require('../split');
const wrap = fn => (req, res, next) => Promise.resolve(fn(req, res)).catch(next);

router.get('/', wrap(async (req, res) => {
  const { rows } = await db.query(
    `SELECT r.id,r.reference,r.amount,r.status,r.created_at,t.id AS payment_id,
      c.id AS customer_id,c.name,t.sale_amount,t.amount AS repaid,t.created_at AS transaction_created_at
     FROM receipts r LEFT JOIN transactions t ON t.receipt_id=r.id AND NOT t.voided
     LEFT JOIN customers c ON c.id=t.customer_id
     WHERE r.shop_id=$1 ORDER BY r.created_at DESC,r.id LIMIT 100`, [req.shopId]);
  const day = await db.query(
    `SELECT COALESCE(SUM(sale_amount),0) AS sales,
      COALESCE(SUM(amount) FILTER(WHERE type='payment'),0) AS repaid,
      COALESCE(SUM(amount) FILTER(WHERE type='credit'),0) AS credit
     FROM transactions WHERE shop_id=$1 AND NOT voided AND
     (created_at AT TIME ZONE 'Asia/Kolkata')::date=(now() AT TIME ZONE 'Asia/Kolkata')::date`, [req.shopId]);
  res.json({receipts: rows, today: day.rows[0], customers: await ledger.listCustomers(req.shopId)});
}));

router.post('/', wrap(async (req,res) => {
  const reference = String(req.body.reference || '').trim().toUpperCase();
  const amount = paise(req.body.amount);
  if (!/^[A-Z0-9_-]{3,40}$/.test(reference) || !amount) throw httpError(400,'Enter a reference and a valid receipt amount.');
  const result = await db.query(
    `INSERT INTO receipts (shop_id, reference, amount, status) VALUES ($1,$2,$3,'SUCCESS')
     ON CONFLICT (shop_id,reference) DO NOTHING RETURNING id`, [req.shopId,reference,amount/100]);
  if (!result.rows.length) throw httpError(409,'Reference already recorded. Select the existing receipt.');
  res.status(201).json(result.rows[0]);
}));

async function receipt(client,shop,id,lock) {
  const {rows} = await client.query('SELECT * FROM receipts WHERE shop_id=$1 AND id=$2'+(lock?' FOR UPDATE':''), [shop,id]);
  const r = rows[0];
  if (!r) throw httpError(404,'Receipt not found.');
  if (r.status!=='SUCCESS') throw httpError(409,'Only successful payments may be posted.');
  const active = await client.query('SELECT id FROM transactions WHERE receipt_id=$1 AND NOT voided',[r.id]);
  if (active.rows.length) throw httpError(409,'Already posted. Refresh to see the current ledger.');
  return r;
}

router.post('/:id/interpret', wrap(async (req,res) => {
  const r = await receipt(db,req.shopId,req.params.id,false);
  const customers = await ledger.listCustomers(req.shopId);
  res.json(interpretSplit(String(req.body.text || '').slice(0,500),customers,paise(r.amount)));
}));

router.post('/:id/post', wrap(async (req,res) => {
  const out = await db.withTx(async client => {
    const r = await receipt(client,req.shopId,req.params.id,true);
    const sale = paise(req.body.sale), paid = paise(req.body.repaid);
    if (sale===null || !paid || sale+paid!==paise(r.amount)) throw httpError(400,'Sale and repayment must exactly match the receipt.');
    const {rows} = await client.query('SELECT id,name FROM customers WHERE shop_id=$1 AND id=$2 FOR UPDATE',[req.shopId,req.body.customerId]);
    if (!rows.length) throw httpError(404,'Choose a customer in this shop.');
    const bal = await client.query(
      `SELECT COALESCE(SUM(CASE WHEN type='credit' THEN amount ELSE -amount END),0) AS due
      FROM transactions WHERE customer_id=$1 AND shop_id=$2 AND NOT voided`,[rows[0].id,req.shopId]);
    const due = Math.round(Number(bal.rows[0].due)*100);
    if (paid>due) throw httpError(409,'Repayment exceeds the outstanding balance. Refresh the ledger.');
    if (paise(req.body.balance)!==due) throw httpError(409,'Balance changed. Refresh and review again.');
    const note = r.reference+' · Sale ₹'+(sale/100)+' · Total ₹'+r.amount;
    const tx = await client.query(
      `INSERT INTO transactions(shop_id, customer_id, type, amount, sale_amount, receipt_id, note)
       VALUES ($1,$2,'payment',$3,$4,$5,$6) RETURNING id`,[req.shopId,rows[0].id,paid/100,sale/100,r.id,note]);
    return {id:tx.rows[0].id, balance:(due-paid)/100, name:rows[0].name};
  });
  res.status(201).json(out);
}));
module.exports=router;
