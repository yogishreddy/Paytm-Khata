'use strict';
const rateLimit = require('express-rate-limit');
const { randomUUID } = require('crypto');
const jwt = require('jsonwebtoken');
const { jwtSecret } = require('./config');
const { createShop } = require('./seed');
const db = require('./db');

module.exports = function publicDemo(app) {
  const html = require('fs').readFileSync(require('path').join(process.env.STATIC_DIR, 'index.html'), 'utf8')
    .replace('<html lang="en"', '<html data-demo="true" lang="en"')
    .replace('<div id="step-phone">', '<div id="step-phone" hidden>')
    .replace('<div class="login-sep"><span>or</span></div>', '<p>Independent prototype · Use fictional data only. Each new session starts with a fresh shop.</p>')
    .replace('btn ghost wide">Try the demo shop', 'btn primary wide">Try the demo shop');
  const userHtml = require('fs').readFileSync(require('path').join(process.env.STATIC_DIR, 'user.html'), 'utf8');
  app.use((req,res,next)=>{
    if(req.path==='/user/')return res.redirect(308,'/user');
    next();
  });
  app.get(['/user', '/user/:slug'], (_req,res)=>res.set('Cache-Control','no-cache').send(userHtml));
  app.get(['/', '/index.html'], (_req,res)=>res.send(html));
  app.post('/api/auth/demo', rateLimit({windowMs:60000,max:40}), async (_req,res,next)=>{
    try {
      await db.query("DELETE FROM shops WHERE created_at < now() - interval '3 hours'");
      const shop = await createShop('guest-'+randomUUID());
      const token = jwt.sign({shopId:shop.id},jwtSecret,{expiresIn:'2h'});
      res.set('Cache-Control','no-store').json({shop,token});
    } catch(err){ next(err); }
  });
  app.use('/api/auth', (_req,res)=>res.status(404).json({error:'Phone login disabled'}));
};
