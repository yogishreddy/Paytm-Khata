'use strict';
const { createApp } = require('./app');
const db = require('./db');
const { seedDemo } = require('./seed');
const cfg = require('./config');
const log = require('./logger');

(async () => {
  await db.waitForDb();
  await db.runMigrations();
  if (!process.env.PUBLIC_DEMO) await seedDemo();

  const app = createApp();
  const server = app.listen(cfg.port, process.env.PUBLIC_DEMO ? '0.0.0.0' : process.env.BOLI_LOCAL ? '127.0.0.1' : undefined, () => log.info(`api listening on :${cfg.port} (${cfg.nodeEnv})`));

  // Graceful shutdown: stop accepting connections, then drain the pool.
  const shutdown = (sig) => {
    log.info(`${sig} received, shutting down`);
    server.close(async () => { await db.close(); process.exit(0); });
    setTimeout(() => process.exit(1), 10000).unref();
  };
  process.on('SIGTERM', () => shutdown('SIGTERM'));
  process.on('SIGINT', () => shutdown('SIGINT'));
})().catch((e) => { log.error({ err: e.message }, 'fatal startup error'); process.exit(1); });
