'use strict';
const fs = require('fs');
const path = require('path');
const { Pool } = require('pg');
const { databaseUrl } = require('./config');
const log = require('./logger');

const pool = process.env.PUBLIC_DEMO ? require('./guest-db') : process.env.BOLI_LOCAL ? require('./local-pg') : new Pool({ connectionString: databaseUrl, max: 10, idleTimeoutMillis: 30000 });
pool.on?.('error', (err) => log.error({ err: err.message }, 'idle pg client error'));

function query(text, params) { return pool.query(text, params); }

// Run fn inside a transaction, rolling back on throw.
async function withTx(fn) {
  if (pool.transaction) return pool.transaction(fn);
  const client = await pool.connect();
  try {
    await client.query('BEGIN');
    const out = await fn(client);
    await client.query('COMMIT');
    return out;
  } catch (e) {
    await client.query('ROLLBACK');
    throw e;
  } finally {
    client.release();
  }
}

async function waitForDb(retries = 30, delayMs = 1500) {
  for (let i = 1; i <= retries; i++) {
    try { await pool.query('SELECT 1'); log.info('database connected'); return; }
    catch (e) { log.warn(`db not ready (${i}/${retries}): ${e.message}`); await new Promise((r) => setTimeout(r, delayMs)); }
  }
  throw new Error('database unavailable after retries');
}

// Lightweight forward-only migration runner, tracked in schema_migrations.
async function runMigrations() {
  await pool.query('CREATE TABLE IF NOT EXISTS schema_migrations (version TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())');
  const dir = path.join(__dirname, '..', 'migrations');
  const files = fs.readdirSync(dir).filter((f) => f.endsWith('.sql')).sort();
  for (const file of files) {
    const { rowCount } = await pool.query('SELECT 1 FROM schema_migrations WHERE version = $1', [file]);
    if (rowCount) continue;
    const sql = fs.readFileSync(path.join(dir, file), 'utf8');
    await withTx(async (c) => {
      await c.query(sql);
      await c.query('INSERT INTO schema_migrations (version) VALUES ($1)', [file]);
    });
    log.info(`applied migration ${file}`);
  }
}

async function close() { await pool.end(); }

module.exports = { pool, query, withTx, waitForDb, runMigrations, close };
