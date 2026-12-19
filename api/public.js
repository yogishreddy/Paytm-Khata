'use strict';
// A single ephemeral process. No real accounts, SMS, payment credentials or disk.
process.env.PUBLIC_DEMO = '1';
process.env.NODE_ENV = 'production';
process.env.BOLI_LOCAL = 'memory';
process.env.STATIC_DIR = require('path').resolve(__dirname, '../web/public');
process.env.EXPOSE_OTP = 'false';
process.env.JWT_SECRET = require('crypto').randomBytes(32).toString('hex');
require('./src/server');
