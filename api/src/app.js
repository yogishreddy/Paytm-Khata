'use strict';
const path = require('path');
const express = require('express');
const cors = require('cors');
const helmet = require('helmet');
const pinoHttp = require('pino-http');
const log = require('./logger');
const db = require('./db');
const { requireAuth } = require('./auth');

function createApp() {
  const app = express();
  app.set('trust proxy', 1);
  // CSP tuned for the app: self scripts, inline styles + style attributes
  // (used for avatar colours / chart), Google Fonts, data: images.
  app.use(helmet({
    contentSecurityPolicy: {
      directives: {
        defaultSrc: ["'self'"],
        scriptSrc: ["'self'"],
        styleSrc: ["'self'", 'https://fonts.googleapis.com', "'unsafe-inline'"],
        styleSrcAttr: ["'unsafe-inline'"],
        fontSrc: ["'self'", 'https://fonts.gstatic.com', 'data:'],
        imgSrc: ["'self'", 'data:'],
        connectSrc: ["'self'"],
      },
    },
  }));
  app.use(cors());
  app.use(express.json({ limit: '64kb' }));
  if (!process.env.PUBLIC_DEMO) app.use(pinoHttp({ logger: log, autoLogging: { ignore: (req) => req.url === '/api/health' } }));

  // Liveness (process up) and readiness (dependencies ok).
  app.get('/api/health', (_req, res) => res.json({ status: 'ok', time: new Date().toISOString() }));
  app.get('/api/ready', async (_req, res) => {
    try { await db.query('SELECT 1'); res.json({ ready: true, db: true }); }
    catch { res.status(503).json({ ready: false, db: false }); }
  });

  // Public auth endpoints.
  if (process.env.PUBLIC_DEMO) require('./public-demo')(app);
  else app.use('/api/auth', require('./routes/auth.routes'));

  // Read-only customer directory is public; merchant profile editing still
  // lives behind the shop session below.
  app.use('/api/public/shops', require('./routes/public-shops.routes'));

  // Everything below requires a valid shop session.
  app.use('/api', requireAuth);
  app.use('/api/shop-profile', require('./routes/shop-profile.routes'));
  app.use('/api/customers', require('./routes/customers.routes'));
  app.use('/api/transactions', require('./routes/transactions.routes'));
  app.use('/api/receipts', require('./routes/receipts.routes'));
  app.use('/api', require('./routes/reports.routes'));

  // Single-service production mode (e.g. Render): also serve the built
  // frontend same-origin. STATIC_DIR points at web/public.
  if (process.env.STATIC_DIR) {
    const dir = process.env.STATIC_DIR;
    app.use(express.static(dir));
    app.get(['/user', '/user/:slug'], (_req, res) => res.sendFile(path.join(dir, 'user.html')));
    app.get('*', (req, res, next) => {
      if (req.path.startsWith('/api') || req.path.startsWith('/stt')) return next();
      if (req.path === '/user/') return res.redirect(308, '/user');
      if (process.env.PUBLIC_DEMO) return res.redirect('/');
      res.sendFile(path.join(dir, 'index.html'));
    });
  }

  app.use((_req, res) => res.status(404).json({ error: 'not found' }));
  app.use((err, req, res, _next) => {
    const status = err.status || 500;
    if (status >= 500) (req.log || log).error({ err: err.message }, 'request failed');
    res.status(status).json({ error: status >= 500 ? 'internal server error' : err.message });
  });
  return app;
}

module.exports = { createApp };
