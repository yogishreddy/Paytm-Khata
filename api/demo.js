'use strict';
// Local, single-process demo. Never override deployment settings in server.js.
process.env.BOLI_LOCAL = process.argv.includes('--fresh') ? 'test' : '1';
process.env.STATIC_DIR = require('path').resolve(__dirname, '../web/public');
process.env.PORT ||= '4180';
process.env.EXPOSE_OTP = 'true';
process.env.JWT_SECRET = require('crypto').randomBytes(32).toString('hex');
require('./src/server');
