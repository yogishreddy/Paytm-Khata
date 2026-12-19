/*
 * Paytm Khata NLU — server-side, single source of truth.
 * Turns a spoken sentence (Telugu / Hindi / English, incl. code-switching)
 * into a structured intent. Pure, dependency-free.
 *
 * parse(text, knownNames) -> {
 *   intent: 'ADD_CREDIT'|'ADD_PAYMENT'|'QUERY_BALANCE'|'QUERY_PENDING'|'DELETE_LAST'|'UNKNOWN',
 *   customerName, amount, date:'today'|'yesterday', needs:string[], raw
 * }
 */
'use strict';

const CURRENCY = ['₹', 'rs.', 'rs', 'rupees', 'rupee', 'rupaye', 'rupaya',
  'rupaiya', 'rupay', 'रुपये', 'रुपए', 'రూపాయలు', 'రూపాయి'];

const KW = {
  del: ['delete', 'remove', 'undo', 'cancel that', 'that was wrong', 'wrong entry',
    'mistake', 'galat', 'galti', 'hata do', 'hata', 'mita do', 'mita',
    'thappu', 'thesi', 'theseyi', 'गलत', 'हटा', 'मिटा', 'తప్పు'],
  queryBalance: ['how much', 'owe', 'owes', 'balance', 'outstanding',
    'kitna', 'kitne', 'kitni', 'baaki', 'baki', 'bakaya', 'baqaya', 'dena hai',
    'entha', 'enta', 'entha undi', 'enta undi', 'ఎంత', 'బాకీ',
    'कितना', 'कितने', 'बाकी', 'बकाया'],
  queryPending: ['pending', 'who owes', 'whose payment', 'list all', 'everyone',
    'all customers', 'all balances', 'kaun kaun', 'kaun', 'kis kis', 'kiska', 'sabka',
    'evaru', 'andari', 'andaru', 'ఎవరు', 'कौन', 'किसका'],
  payment: ['paid', 'pay ', 'payment', 'gave', 'given', 'returned', 'return ',
    'settled', 'settle', 'deposit', 'collected', 'collection',
    'diya', 'diye', 'diyaa', 'de diya', 'chukaya', 'chukaye', 'chukta', 'jama',
    'wapas', 'wapis', 'bhar diya', 'laut',
    'ichadu', 'ichaadu', 'ichindi', 'ichinda', 'ichaaru', 'chellinchadu',
    'chellincharu', 'chellincha', 'kattadu', 'kattaru',
    'दिया', 'दिये', 'चुकाया', 'जमा', 'वापस', 'ఇచ్చాడు', 'ఇచ్చారు',
    'చెల్లించాడు', 'కట్టాడు', 'జమ'],
  credit: ['credit', 'borrowed', 'borrow', 'took', 'take', 'loan', 'on credit',
    'khata', 'udhaar', 'udhar', 'udhari', 'udhaari', 'liya', 'liye', 'le gaya',
    'le liya', 'le kar', 'kharida', 'khareeda', 'kharid',
    'aruvu', 'appu', 'teesukunnadu', 'teesukunnaru', 'teesukella', 'pattukella',
    'उधार', 'लिया', 'ले गया', 'ले लिया', 'ఖాతా', 'అరువు', 'అప్పు',
    'తీసుకున్నాడు', 'తీసుకెళ్లాడు'],
  // "Pay off the whole balance" — no amount needed.
  settle: ['settle', 'settled', 'settle up', 'settle all', 'cleared', 'clear all',
    'clear karo', 'full payment', 'fully paid', 'paid in full', 'full and final',
    'pura diya', 'poora de diya', 'poora diya', 'pura de diya', 'sab de diya',
    'sab chukta', 'sara diya', 'hisaab clear', 'khata clear', 'hisab clear',
    'complete payment', 'mottam ichadu', 'motham ichadu', 'antha ichadu', 'full paid',
    'पूरा दिया', 'पूरा चुका', 'हिसाब', 'మొత్తం', 'అంతా'],
};

const CONNECTORS = ['the', 'a', 'an', 'to', 'me', 'my', 'of', 'for', 'from', 'and',
  'on', 'in', 'at', 'is', 'was', 'has', 'have', 'today', 'yesterday', 'now',
  'worth', 'total', 'amount', 'some', 'add', 'record', 'note', 'please', 'it',
  'ne', 'ka', 'ki', 'ko', 'se', 'ke', 'mein', 'hai', 'ho', 'tha',
  'aaj', 'kal', 'abhi', 'kuch', 'ku', 'nundi', 'ivala', 'ninna', 'ippudu', 'oka', 'konni'];

const UNITS = {
  zero: 0, one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8,
  nine: 9, ten: 10, eleven: 11, twelve: 12, twenty: 20, thirty: 30, forty: 40,
  fifty: 50, sixty: 60, seventy: 70, eighty: 80, ninety: 90,
  ek: 1, do: 2, teen: 3, char: 4, chaar: 4, paanch: 5, panch: 5, chhe: 6, che: 6,
  saat: 7, aath: 8, nau: 9, das: 10, bees: 20, pachas: 50, pachaas: 50,
  okati: 1, rendu: 2, moodu: 3, mudu: 3, nalugu: 4, aidu: 5, aaru: 6, edu: 7,
  enimidi: 8, tommidi: 9, padi: 10, iravai: 20, nalabhai: 40, yabhai: 50, yabai: 50,
};
const SCALES = {
  hundred: 100, sau: 100, vanda: 100, vandalu: 100, vandala: 100,
  thousand: 1000, hazaar: 1000, hazar: 1000, veyyi: 1000, vey: 1000, vela: 1000,
  lakh: 100000, lakhs: 100000,
};

function norm(s) {
  return (' ' + String(s || '').toLowerCase() + ' ').replace(/[.,!?]/g, ' ').replace(/\s+/g, ' ');
}
function hasAny(text, list) { return list.some((k) => text.indexOf(k) !== -1); }

function extractAmount(text) {
  const cleaned = text.replace(/,/g, '');
  const anchored =
    cleaned.match(/(?:₹|rs\.?|rupees?|rupaye?|rupaya|rupaiya)\s*(\d+(?:\.\d+)?)/) ||
    cleaned.match(/(\d+(?:\.\d+)?)\s*(?:₹|rs\.?|rupees?|rupaye?|rupaya|rupaiya|रुपये|రూపాయలు)/);
  if (anchored) return parseFloat(anchored[1]);
  const nums = cleaned.match(/\d+(?:\.\d+)?/g);
  if (nums) {
    for (const n of nums) {
      const v = parseFloat(n);
      if (!(n.length === 4 && v >= 1900 && v <= 2099)) return v;
    }
    return parseFloat(nums[0]);
  }
  return extractNumberWords(cleaned);
}
function extractNumberWords(text) {
  const tokens = text.split(/\s+/);
  let total = 0, current = 0, found = false;
  for (const t of tokens) {
    if (Object.prototype.hasOwnProperty.call(UNITS, t)) { current += UNITS[t]; found = true; }
    else if (Object.prototype.hasOwnProperty.call(SCALES, t)) { current = (current || 1) * SCALES[t]; total += current; current = 0; found = true; }
  }
  total += current;
  return found && total > 0 ? total : null;
}
function extractDate(text) { return /\b(yesterday|kal|ninna)\b/.test(text) ? 'yesterday' : 'today'; }

function buildStop() {
  const stop = {};
  CONNECTORS.forEach((w) => { stop[w.trim()] = true; });
  CURRENCY.forEach((w) => { stop[w.trim()] = true; });
  Object.keys(KW).forEach((k) => KW[k].forEach((p) => p.trim().split(/\s+/).forEach((w) => { stop[w] = true; })));
  Object.keys(UNITS).forEach((w) => { stop[w] = true; });
  Object.keys(SCALES).forEach((w) => { stop[w] = true; });
  return stop;
}
const STOP = buildStop();
const title = (s) => { s = String(s).trim(); return s.charAt(0).toUpperCase() + s.slice(1); };

function extractName(text, knownNames) {
  if (knownNames && knownNames.length) {
    for (const kn of knownNames) {
      const k = String(kn).toLowerCase();
      if (k && text.indexOf(' ' + k + ' ') !== -1) return title(kn);
    }
  }
  for (const t of text.trim().split(/\s+/)) {
    if (!t || /\d/.test(t) || STOP[t] || t.length < 2) continue;
    return title(t);
  }
  return null;
}

function parse(rawText, knownNames) {
  const raw = String(rawText || '').trim();
  const text = norm(raw);
  const isQuestion = /\?\s*$/.test(raw) ||
    hasAny(text, ['how much', 'kitna', 'kitne', 'entha', 'enta', 'kaun', 'evaru', 'who']);

  const amount = extractAmount(text);
  const name = extractName(text, knownNames);
  const result = { intent: 'UNKNOWN', customerName: name, amount, date: extractDate(text), needs: [], raw };

  if (hasAny(text, KW.del)) { result.intent = 'DELETE_LAST'; return result; }
  if (hasAny(text, KW.queryPending)) { result.intent = 'QUERY_PENDING'; result.customerName = null; return result; }
  if (hasAny(text, KW.queryBalance) && (isQuestion || !amount)) {
    result.intent = 'QUERY_BALANCE';
    if (!name) result.needs.push('name');
    return result;
  }
  // "Rakesh settled / pura de diya / hisaab clear" with no amount -> pay the
  // whole outstanding balance (resolved server-side).
  if (hasAny(text, KW.settle) && !amount) {
    result.intent = 'SETTLE';
    if (!name) result.needs.push('name');
    return result;
  }
  if (hasAny(text, KW.payment)) result.intent = 'ADD_PAYMENT';
  else if (hasAny(text, KW.credit)) result.intent = 'ADD_CREDIT';
  else if (amount && name) { result.intent = 'ADD_CREDIT'; result.needs.push('type'); }
  else { result.intent = 'UNKNOWN'; return result; }

  if (!amount) result.needs.push('amount');
  if (!name) result.needs.push('name');
  return result;
}

module.exports = { parse, extractAmount, extractName, extractNumberWords };
