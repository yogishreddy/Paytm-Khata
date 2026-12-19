'use strict';
const db = require('./db');
const { demoPhone } = require('./config');
const log = require('./logger');

// Idempotently create a demo shop with realistic data, for an instant demo.
// Runs only when there are no shops yet.
async function seedDemo() {
  const { rows } = await db.query('SELECT count(*)::int AS n FROM shops');
  let demo;
  if (rows[0].n === 0) {
    demo = await createShop(demoPhone);
    log.info('seeded demo shop');
  } else {
    const existing = await db.query('SELECT id FROM shops WHERE owner_phone=$1', [demoPhone]);
    demo = existing.rows[0];
  }
  if (demo) {
    await db.query(
      `INSERT INTO shop_profiles (shop_id,slug,display_name,description,address,public_phone,published)
       VALUES ($1,$2,$3,$4,$5,NULL,true) ON CONFLICT (shop_id) DO NOTHING`,
      [demo.id, 'demo-kirana-store', 'Demo Kirana Store',
        'A sample neighborhood shop profile. This listing uses fictional demo data.', 'Demo location']
    );
  }
}

async function createShop(owner) {
  return db.withTx(async (c) => {
    const shop = (await c.query(
      'INSERT INTO shops (name, owner_phone) VALUES ($1, $2) RETURNING id',
      ['Demo Kirana Store', owner]
    )).rows[0];

    const custRows = [
      ['Ravi', null, false],
      ['Ramesh', '98xxxxxx01', true],
      ['Sita', '98xxxxxx02', true],
      ['Anil', '98xxxxxx03', false],
      ['Lakshmi', '98xxxxxx04', true],
      ['Venkat', '98xxxxxx05', false],
    ];
    const ids = {};
    for (const [name, phone, consent] of custRows) {
      ids[name] = (await c.query(
        'INSERT INTO customers (shop_id, name, phone, reminder_consent) VALUES ($1,$2,$3,$4) RETURNING id',
        [shop.id, name, phone, consent]
      )).rows[0].id;
    }

    await c.query(`INSERT INTO receipts (shop_id,reference,amount,status) VALUES
      ($1,'QR-1042',1000,'SUCCESS'),($1,'QR-1039',1000,'PENDING'),
      ($1,'QR-1036',450,'SUCCESS')`, [shop.id]);

    const tx = [
      ['Ravi', 'credit', 1500, 'Opening balance', "now() - interval '7 days'"],
      ['Ramesh', 'credit', 350, 'groceries', "now() - interval '6 days'"],
      ['Ramesh', 'payment', 150, '', "now() - interval '2 days'"],
      ['Ramesh', 'credit', 90, 'biscuits', "now() - interval '3 hours'"],
      ['Sita', 'credit', 500, 'rice & oil', "now() - interval '5 days'"],
      ['Sita', 'payment', 200, '', "now() - interval '1 day'"],
      ['Anil', 'credit', 220, 'milk', "now() - interval '3 days'"],
      ['Anil', 'payment', 220, '', "now() - interval '1 day'"],
      ['Lakshmi', 'credit', 780, 'monthly', "now() - interval '1 day'"],
      ['Venkat', 'credit', 120, 'snacks', "now() - interval '2 hours'"],
      ['Venkat', 'credit', 260, 'vegetables', "now() - interval '30 minutes'"],
    ];
    for (const [name, type, amount, note, when] of tx) {
      await c.query(
        `INSERT INTO transactions (shop_id, customer_id, type, amount, note, created_at)
         VALUES ($1,$2,$3,$4,$5, ${when})`,
        [shop.id, ids[name], type, amount, note]
      );
    }
    return {id:shop.id, name:'Demo Kirana Store'};
  });
}

module.exports = { seedDemo, createShop };
