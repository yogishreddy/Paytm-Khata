/* Paytm Khata frontend — auth, REST client, speech I/O, ledger UI, PWA. */
(function () {
  'use strict';

  /* ----------------------------- state ---------------------------------- */
  var API = '';
  var token = localStorage.getItem('bl.token') || null;
  var LANG = localStorage.getItem('bl.lang') || 'en-IN';
  var loginPhone = '';
  var authBusy = false, approvalBusy = false, approvalUncertain = false, desk, receiptVoice = false, formReturnFocus = null;

  /* ----------------------------- API client ----------------------------- */
  async function api(path, opts) {
    opts = opts || {};
    var headers = Object.assign({ 'Content-Type': 'application/json' }, opts.headers || {});
    if (token) headers.Authorization = 'Bearer ' + token;
    var res = await fetch(API + path, Object.assign({}, opts, { headers: headers }));
    if (res.status === 401 && token) { doLogout(); var authError = new Error('Session expired, please sign in again'); authError.status = 401; throw authError; }
    var body = null;
    try { body = await res.json(); } catch (e) {}
    if (!res.ok) { var error = new Error((body && body.error) || ('HTTP ' + res.status)); error.status = res.status; throw error; }
    return body;
  }
  // Authenticated binary download (CSV) — needs the header, so fetch then blob.
  async function download(path, filename) {
    var res = await fetch(API + path, { headers: token ? { Authorization: 'Bearer ' + token } : {} });
    if (!res.ok) { toast('Download failed', 'err'); return; }
    var blob = await res.blob();
    var url = URL.createObjectURL(blob);
    var a = document.createElement('a'); a.href = url; a.download = filename; a.click();
    setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
  }

  /* ----------------------------- language -------------------------------- */
  var PHRASE = {
    'en-IN': {
      greet: 'Welcome! Tap the mic and tell me what to record or check.',
      confirm: function (n, a, t) { return n + ', ' + a + ' rupees, ' + (t === 'credit' ? 'added as credit' : 'payment') + '. Should I save this?'; },
      saved: function (n, a, t) { return 'Saved. ' + n + ', ' + a + ' rupees ' + (t === 'credit' ? 'credit' : 'payment') + '.'; },
      balance: function (n, b) { return b > 0 ? n + ' owes you ' + money(b) + '.' : b < 0 ? n + ' has an advance of ' + money(-b) + '.' : n + ' has no pending balance.'; },
      unknownCust: function (n) { return 'I do not have a customer named ' + n + ' yet.'; },
      needAmount: 'I could not clearly hear the amount. Please say it again — for example, "three hundred fifty rupees".',
      needName: 'I could not catch the customer name. Whose transaction is it?',
      pendingNone: 'Nobody has a pending balance right now.',
      pendingList: function (n) { return n + (n === 1 ? ' customer has' : ' customers have') + ' pending payments.'; },
      deleted: 'Done, I voided the last entry.',
      notUnderstood: 'Sorry, I did not understand. Try "Ramesh took 350 rupees on credit".',
      settledNone: function (n) { return n + ' is already settled — nothing pending.'; },
      listening: 'Listening…',
    },
    'hi-IN': {
      greet: 'Namaste! Mic dabaiye aur bataiye kya likhna ya dekhna hai.',
      confirm: function (n, a, t) { return n + ', ' + a + ' rupaye, ' + (t === 'credit' ? 'udhaar' : 'bhugtan') + '. Save karun?'; },
      saved: function (n, a, t) { return 'Save ho gaya. ' + n + ', ' + a + ' rupaye ' + (t === 'credit' ? 'udhaar' : 'jama') + '.'; },
      balance: function (n, b) { return b > 0 ? n + ' ko aapke ' + money(b) + ' dene hain.' : b < 0 ? n + ' ne ' + money(-b) + ' zyada diye hain.' : n + ' ka koi baaki nahi hai.'; },
      unknownCust: function (n) { return n + ' naam ka koi customer abhi nahi hai.'; },
      needAmount: 'Rakam saaf nahi suni. Kripya dobara boliye, jaise "teen sau pachaas rupaye".',
      needName: 'Customer ka naam samajh nahi aaya. Kiska transaction hai?',
      pendingNone: 'Abhi kisi ka baaki nahi hai.',
      pendingList: function (n) { return n + ' customers ka paisa baaki hai.'; },
      deleted: 'Ho gaya, pichhli entry void kar di.',
      notUnderstood: 'Maaf kijiye, samajh nahi aaya. Boliye "Ramesh ne 350 rupaye udhaar liye".',
      settledNone: function (n) { return n + ' ka koi baaki nahi hai — already settled.'; },
      listening: 'Sun raha hoon…',
    },
    'te-IN': {
      greet: 'Namaskaram! Mic nokkandi, emi record cheyyalo cheppandi.',
      confirm: function (n, a, t) { return n + ', ' + a + ' rupayalu, ' + (t === 'credit' ? 'aruvu' : 'chellimpu') + '. Save cheyyana?'; },
      saved: function (n, a, t) { return 'Save ayyindi. ' + n + ', ' + a + ' rupayalu ' + (t === 'credit' ? 'aruvu' : 'jama') + '.'; },
      balance: function (n, b) { return b > 0 ? n + ' meeku ' + money(b) + ' ivvali.' : b < 0 ? n + ' ' + money(-b) + ' ekkuva ichaaru.' : n + ' ki emi baaki ledu.'; },
      unknownCust: function (n) { return n + ' ane customer inka ledu.'; },
      needAmount: 'Mottam spashtanga vinipinchaledu. Marokasari cheppandi, udaharanaki "moodu vandala yabhai rupayalu".',
      needName: 'Customer peru ardham kaledu. Evari transaction idi?',
      pendingNone: 'Ippudu evariki baaki ledu.',
      pendingList: function (n) { return n + ' mandi customers ki baaki undi.'; },
      deleted: 'Ayyindi, chivari entry void chesanu.',
      notUnderstood: 'Kshaminchandi, ardham kaledu. "Ramesh 350 rupayalu aruvu teesukunnadu" ani cheppandi.',
      settledNone: function (n) { return n + ' already settled, emi baaki ledu.'; },
      listening: 'Vintunnanu…',
    },
  };
  function P() { return PHRASE[LANG] || PHRASE['en-IN']; }

  /* ----------------------------- utilities ------------------------------ */
  function el(id) { return document.getElementById(id); }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]; }); }
  function money(n) { return '₹' + Number(n).toLocaleString('en-IN'); }
  function setStatus(t) { if (receiptVoice && el('rd-message')) el('rd-message').textContent = t; if (el('status')) el('status').textContent = t; }
  function initials(name) { var p = name.trim().split(/\s+/); return (p[0][0] + (p[1] ? p[1][0] : '')).toUpperCase(); }
  function requestId() {
    if (window.crypto && window.crypto.randomUUID) return window.crypto.randomUUID();
    return Date.now().toString(36) + '-' + Math.random().toString(36).slice(2) + '-' + Math.random().toString(36).slice(2);
  }
  function persistPendingApproval(draft) {
    try {
      sessionStorage.setItem('bl.pendingApproval', JSON.stringify({
        customerName: draft.customerName, amount: draft.amount, type: draft.type, note: draft.note || '',
        transcript: draft.transcript || '', source: draft.source || 'manual', expectedBalance: draft.previousBalance,
        idempotencyKey: draft.idempotencyKey, approvalAttempted: true,
      }));
      return true;
    } catch (e) { return false; }
  }
  function clearPendingApproval() { try { sessionStorage.removeItem('bl.pendingApproval'); } catch (e) {} }
  function avatarColor(name) { var h = 0; for (var i = 0; i < name.length; i++) h = name.charCodeAt(i) + ((h << 5) - h); return 'hsl(' + (Math.abs(h) % 360) + ' 55% 48%)'; }
  function toast(msg, kind) {
    var t = document.createElement('div'); t.className = 'toast' + (kind ? ' ' + kind : ''); t.textContent = msg;
    el('toasts').appendChild(t);
    setTimeout(function () { t.style.opacity = '0'; setTimeout(function () { t.remove(); }, 300); }, 3400);
  }

  /* --------------------------- icon set (SVG) ---------------------------- */
  function svg(inner, filled) {
    return '<svg class="ico" viewBox="0 0 24 24" fill="' + (filled ? 'currentColor' : 'none') + '" stroke="' + (filled ? 'none' : 'currentColor') + '" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' + inner + '</svg>';
  }
  var ICON = {
    mic: svg('<path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="23"/><line x1="8" y1="23" x2="16" y2="23"/>'),
    stop: svg('<rect x="6" y="6" width="12" height="12" rx="2.5"/>', true),
    users: svg('<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>'),
    book: svg('<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/>'),
    chart: svg('<line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/>'),
    plus: svg('<line x1="12" y1="5" x2="12" y2="19"/><line x1="5" y1="12" x2="19" y2="12"/>'),
    check: svg('<polyline points="20 6 9 17 4 12"/>'),
    trash: svg('<polyline points="3 6 5 6 21 6"/><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>'),
    refresh: svg('<polyline points="23 4 23 10 17 10"/><polyline points="1 20 1 14 7 14"/><path d="M3.51 9a9 9 0 0 1 14.85-3.36L23 10M1 14l4.64 4.36A9 9 0 0 0 20.49 15"/>'),
    bell: svg('<path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/>'),
    download: svg('<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/>'),
    logout: svg('<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" y1="12" x2="9" y2="12"/>'),
  };

  /* ------------------------------- TTS ----------------------------------- */
  function speak(text) {
    setStatus(text);
    if (!('speechSynthesis' in window)) return;
    try { window.speechSynthesis.cancel(); var u = new SpeechSynthesisUtterance(text); u.lang = LANG; u.rate = 0.98; window.speechSynthesis.speak(u); } catch (e) {}
  }

  /* ------------------------------- STT (self-hosted Whisper) ------------- */
  // Tap-to-talk: record the mic, auto-stop on silence, POST the clip to the
  // local faster-whisper service (/stt/transcribe), feed transcript to interpret.
  // Forced to 'en' so Hindi/Telugu is romanized to Latin, matching the roman NLU.

  var media = { rec: null, chunks: [], stream: null, ctx: null, raf: 0, recording: false, speechSeen: false, lastSound: 0, start: 0 };
  function micSupported() { return !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && window.MediaRecorder); }

  function setMic(on) {
    if (el('rd-mic')) el('rd-mic').classList.toggle('primary', on);
    media.recording = on;
    el('mic').classList.toggle('on', on);
    el('mic').innerHTML = on ? ICON.stop : ICON.mic;
    el('ring').classList.toggle('live', on);
    el('mic').setAttribute('aria-pressed', on ? 'true' : 'false');
  }

  async function toggleRecord() {
    if (media.recording) { stopRecording(); return; }
    if (!micSupported()) { toast('Microphone not supported in this browser', 'warn'); return; }
    try { window.speechSynthesis && window.speechSynthesis.cancel(); } catch (e) {}
    try { media.stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } }); }
    catch (e) { setStatus('Microphone blocked — allow mic access and reload.'); return; }
    var mime = MediaRecorder.isTypeSupported('audio/webm;codecs=opus') ? 'audio/webm;codecs=opus'
      : (MediaRecorder.isTypeSupported('audio/webm') ? 'audio/webm' : '');
    media.rec = mime ? new MediaRecorder(media.stream, { mimeType: mime }) : new MediaRecorder(media.stream);
    media.chunks = [];
    media.rec.ondataavailable = function (e) { if (e.data && e.data.size) media.chunks.push(e.data); };
    media.rec.onstop = onRecordStop;
    media.rec.start();
    setMic(true); setStatus(P().listening); el('transcript').textContent = '';
    media.start = media.lastSound = Date.now(); media.speechSeen = false;
    startVad();
  }

  // Simple voice-activity detection to auto-stop after a pause.
  function startVad() {
    try {
      media.ctx = new (window.AudioContext || window.webkitAudioContext)();
      var src = media.ctx.createMediaStreamSource(media.stream);
      var an = media.ctx.createAnalyser(); an.fftSize = 512; src.connect(an);
      var buf = new Uint8Array(an.fftSize);
      var tick = function () {
        if (!media.recording) return;
        an.getByteTimeDomainData(buf);
        var sum = 0; for (var i = 0; i < buf.length; i++) { var v = (buf[i] - 128) / 128; sum += v * v; }
        var rms = Math.sqrt(sum / buf.length), now = Date.now();
        if (rms > 0.025) { media.speechSeen = true; media.lastSound = now; }
        if ((now - media.start > 12000) ||                                   // hard cap 12s
            (media.speechSeen && now - media.lastSound > 1200) ||            // pause after speech
            (!media.speechSeen && now - media.start > 5000)) {               // nothing said
          stopRecording(); return;
        }
        media.raf = requestAnimationFrame(tick);
      };
      media.raf = requestAnimationFrame(tick);
    } catch (e) { /* VAD optional — tap mic again to stop */ }
  }

  function stopRecording() {
    if (!media.recording) return;
    setMic(false);
    try { if (media.rec && media.rec.state !== 'inactive') media.rec.stop(); } catch (e) {}
    if (media.raf) cancelAnimationFrame(media.raf);
    try { media.stream && media.stream.getTracks().forEach(function (t) { t.stop(); }); } catch (e) {}
    try { media.ctx && media.ctx.close(); } catch (e) {}
  }

  async function onRecordStop() {
    if (!media.chunks.length || !media.speechSeen) { setStatus('I did not hear anything — tap the mic and speak.'); return; }
    setStatus('Transcribing…');
    var blob = new Blob(media.chunks, { type: media.chunks[0].type || 'audio/webm' });
    var fd = new FormData(); fd.append('audio', blob, 'clip.webm'); fd.append('language', receiptVoice ? LANG.slice(0,2) : 'en');
    try {
      var res = await fetch('/stt/transcribe', { method: 'POST', body: fd });
      var data = await res.json().catch(function () { return {}; });
      if (!res.ok || !data.text) { setStatus('Could not transcribe that — please try again.'); return; }
      el('transcript').textContent = '“' + data.text + '”';
      interpret(data.text);
    } catch (e) { setStatus('Transcription service unreachable.'); fallbackToWeb('Whisper unavailable — using built-in voice.'); }
  }

  /* ----------- Voice engine selection + Web Speech fallback ------------- */
  // Prefer self-hosted Whisper; if its service isn't healthy (still loading,
  // or not built), fall back to the browser's built-in recognizer so voice
  // keeps working instantly — same as before.
  var SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  var useWhisper = false, webRecog = null;

  async function detectVoiceEngine() {
    try {
      var r = await fetch('/stt/health', { cache: 'no-store' });
      useWhisper = r.ok && (await r.json()).status === 'ok';
    } catch (e) { useWhisper = false; }
    el('nosr').hidden = !(!useWhisper && !SR);
    el('voice-mode').textContent = useWhisper ? 'Whisper (local)' : (SR ? 'built-in voice' : 'unavailable');
  }
  function onMicClick() { receiptVoice = !!el('rd-text') && !el('receipt-desk').hidden; if (useWhisper) toggleRecord(); else startWebSpeech(); }
  // If Whisper fails mid-use, switch to the browser engine from here on.
  function fallbackToWeb(msg) {
    if (SR) { useWhisper = false; el('voice-mode').textContent = 'built-in voice'; toast(msg, 'warn'); }
    else toast('Voice unavailable', 'err');
  }
  function startWebSpeech() {
    if (!SR) { toast('Voice input not available in this browser', 'warn'); return; }
    if (webRecog) { try { webRecog.stop(); } catch (e) {} return; }
    try { window.speechSynthesis && window.speechSynthesis.cancel(); } catch (e) {}
    webRecog = new SR(); webRecog.lang = LANG; webRecog.interimResults = true; webRecog.continuous = false; webRecog.maxAlternatives = 1;
    webRecog.onstart = function () { setMic(true); setStatus(P().listening); el('transcript').textContent = ''; };
    webRecog.onerror = function (e) { setMic(false); webRecog = null; setStatus(e.error === 'not-allowed' ? 'Microphone blocked — allow mic access and reload.' : 'Did not catch that — tap the mic again.'); };
    webRecog.onend = function () { setMic(false); webRecog = null; };
    webRecog.onresult = function (ev) {
      var interim = '', final = '';
      for (var i = ev.resultIndex; i < ev.results.length; i++) { var r = ev.results[i]; if (r.isFinal) final += r[0].transcript; else interim += r[0].transcript; }
      el('transcript').textContent = '“' + (final || interim).trim() + '”';
      if (final) interpret(final.trim());
    };
    try { webRecog.start(); } catch (e) {}
  }

  /* --------------------------- voice → action ---------------------------- */
  async function interpret(text) {
    if (receiptVoice) return desk.receive(text);
    if ((text.replace(/(\d),(?=\d{3})/g, '$1').match(/\d+(?:\.\d+)?/g) || []).length > 1) {
      setStatus('Several amounts heard. For a mixed payment, choose Receipts and select its reference.');
      return;
    }
    if (!text) return;
    setStatus('Thinking…');
    var r;
    try { r = await api('/api/transactions/interpret', { method: 'POST', body: JSON.stringify({ text: text, lang: LANG }) }); }
    catch (e) { setStatus('Server error.'); toast(e.message, 'err'); return; }

    if (r.intent === 'DELETE_LAST') return beginUndoReview();
    if (r.intent === 'SETTLED_NONE') { var sm = P().settledNone(r.answer.name); speak(sm); showAnswer('<div class="big">' + esc(sm) + '</div>'); return; }
    if (r.intent === 'QUERY_PENDING') {
      var list = (r.answer && r.answer.pending) || [];
      if (!list.length) { speak(P().pendingNone); showAnswer('<div class="big">' + P().pendingNone + '</div>'); return; }
      speak(P().pendingList(list.length));
      showAnswer('<div class="ans-head">Pending payments</div>' + list.map(function (c) { return '<div class="ans-row"><span>' + esc(c.name) + '</span><b class="chip owe">' + money(c.balance) + '</b></div>'; }).join(''));
      return;
    }
    if (r.intent === 'QUERY_BALANCE') {
      if (r.needs && r.needs.indexOf('name') !== -1) { speak(P().needName); return; }
      if (!r.answer.known) { speak(P().unknownCust(r.answer.name)); showAnswer('<div class="big">' + esc(P().unknownCust(r.answer.name)) + '</div>'); return; }
      var msg = P().balance(r.answer.name, r.answer.balance);
      speak(msg); showAnswer('<div class="ans-head">' + esc(r.answer.name) + '</div><div class="big">' + esc(msg) + '</div>');
      return;
    }
    if (r.intent === 'ADD_CREDIT' || r.intent === 'ADD_PAYMENT') {
      if (r.needs && r.needs.indexOf('amount') !== -1) { speak(P().needAmount); return; }
      if (r.needs && r.needs.indexOf('name') !== -1) { speak(P().needName); return; }
      openTransactionReview({ customerName: r.draft.customerName, amount: r.draft.amount, type: r.draft.type, transcript: text, source: 'voice' })
        .then(function (ready) { if (ready) speak(P().confirm(r.draft.customerName, r.draft.amount, r.draft.type)); });
      return;
    }
    speak(P().notUnderstood);
  }
  /* ------------------------------ rendering ------------------------------ */
  function showAnswer(html) { el('answer').innerHTML = html; el('answer').hidden = false; }
  function skeleton(box, n) { box.innerHTML = Array.apply(null, { length: n }).map(function () { return '<div class="sk"></div>'; }).join(''); }

  async function renderCustomers() {
    var box = el('customers'); skeleton(box, 4);
    try {
      var list = await api('/api/customers');
      el('cust-count').textContent = list.length + ' total';
      box.innerHTML = list.length ? list.map(function (c) {
        var cls = c.balance > 0 ? 'owe' : c.balance < 0 ? 'adv' : 'zero';
        var label = c.balance > 0 ? 'owes ' + money(c.balance) : c.balance < 0 ? 'advance ' + money(-c.balance) : 'settled';
        return '<div class="row tap" data-cid="' + c.id + '"><div class="avatar" style="background:' + avatarColor(c.name) + '">' + esc(initials(c.name)) + '</div>' +
          '<div class="meta"><div class="who">' + esc(c.name) + (c.reminderConsent ? ' <span class="tag-ok">reminders on</span>' : '') + '</div>' + (c.phone ? '<div class="sub">' + esc(c.phone) + '</div>' : '') + '</div>' +
          '<span class="chip ' + cls + '">' + label + '</span></div>';
      }).join('') : '<p class="empty">No customers yet. Add one from the Speak tab.</p>';
      Array.prototype.forEach.call(box.querySelectorAll('.tap'), function (row) { row.onclick = function () { openCustomer(row.dataset.cid); }; });
    } catch (e) { box.innerHTML = '<p class="empty">Could not load customers.</p>'; }
  }

  async function renderHistory() {
    var box = el('history'); skeleton(box, 5);
    try {
      var tx = await api('/api/transactions?limit=100');
      if (!tx.length) { box.innerHTML = '<p class="empty">No transactions yet.</p>'; return; }
      var html = '', lastDay = '';
      tx.forEach(function (t) {
        var d = new Date(t.created_at);
        var day = d.toLocaleDateString('en-IN', { weekday: 'short', day: '2-digit', month: 'short' });
        if (day !== lastDay) { html += '<div class="date-head">' + day + '</div>'; lastDay = day; }
        var time = d.toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' });
        html += '<div class="row' + (t.voided ? ' voided' : '') + '"><div class="avatar" style="background:' + avatarColor(t.customer_name) + '">' + esc(initials(t.customer_name)) + '</div>' +
          '<div class="meta"><div class="who">' + esc(t.customer_name) + (t.note ? ' <span class="note">· ' + esc(t.note) + '</span>' : '') + (t.voided ? ' <span class="tag-void">void</span>' : '') + '</div>' +
          '<div class="sub">' + time + ' · ' + (t.type === 'credit' ? 'Credit' : 'Payment') + '</div></div>' +
          '<span class="amt ' + t.type + '">' + (t.type === 'credit' ? '+' : '−') + money(t.amount).slice(1) + '</span>' +
          (t.voided ? '' : '<button class="del" data-id="' + t.id + '" title="Review void" aria-label="Review void of ' + money(t.amount) + ' for ' + esc(t.customer_name) + '">' + ICON.trash + '</button>') + '</div>';
      });
      box.innerHTML = html;
      Array.prototype.forEach.call(box.querySelectorAll('.del'), function (btn) {
        btn.onclick = function () {
          var transaction = tx.find(function (entry) { return String(entry.id) === btn.dataset.id; });
          if (transaction) openVoidReview(transaction);
        };
      });
    } catch (e) { box.innerHTML = '<p class="empty">Could not load history.</p>'; }
  }

  async function renderSummary() {
    try {
      var s = await api('/api/summary');
      el('summary').innerHTML = statCard('Credit given today', money(s.creditToday), '') + statCard('Collected today', money(s.paymentToday), '') +
        statCard("Today's entries", String(s.countToday), '') + statCard('Outstanding', money(s.totalOutstanding), 'accent');
    } catch (e) { el('summary').innerHTML = '<p class="empty">Could not load summary.</p>'; }
    try { renderChart(await api('/api/trend?days=7')); } catch (e) { el('chart').innerHTML = ''; }
    loadShopProfile();
  }
  async function loadShopProfile() {
    try {
      var profile = await api('/api/shop-profile');
      el('profile-name').value = profile.displayName;
      el('profile-slug').value = profile.slug;
      el('profile-description').value = profile.description;
      el('profile-address').value = profile.address;
      el('profile-phone').value = profile.publicPhone;
      el('profile-published').checked = profile.published;
      el('profile-preview').href = profile.published ? '/user/' + encodeURIComponent(profile.slug) : '/user';
      el('profile-preview').textContent = profile.published ? 'Preview public profile' : 'View customer directory';
      el('profile-status').textContent = profile.published ? 'Your profile is published.' : 'Your profile is private until you publish it.';
    } catch (error) { el('profile-status').textContent = 'Could not load shop profile: ' + error.message; }
  }
  async function saveShopProfile() {
    var button = el('profile-save'); button.disabled = true;
    el('profile-status').textContent = 'Saving…';
    try {
      var data = await api('/api/shop-profile', {method:'PUT', body:JSON.stringify({
        displayName:el('profile-name').value, slug:el('profile-slug').value, description:el('profile-description').value,
        address:el('profile-address').value, publicPhone:el('profile-phone').value,
        published:el('profile-published').checked,
      })});
      el('profile-preview').href = data.published ? '/user/' + encodeURIComponent(data.slug) : '/user';
      el('profile-preview').textContent = data.published ? 'Preview public profile' : 'View customer directory';
      el('profile-status').textContent = data.published ? 'Published. Open your public shop profile.' : 'Saved privately. Publish it when you are ready.';
      toast('Shop profile saved');
    } catch (error) { el('profile-status').textContent = error.message; toast(error.message, 'err'); }
    finally { button.disabled = false; }
  }
  function statCard(label, value, cls) { return '<div class="stat ' + cls + '"><div class="v">' + value + '</div><div class="l">' + label + '</div></div>'; }
  function renderChart(data) {
    var W = 320, H = 150, pad = 22, bw = (W - pad * 2) / data.length;
    var max = Math.max(1, Math.max.apply(null, data.map(function (d) { return Math.max(d.credit, d.payment); })));
    var bars = data.map(function (d, i) {
      var x = pad + i * bw, hc = (d.credit / max) * (H - pad * 2), hp = (d.payment / max) * (H - pad * 2), bwi = bw * 0.3;
      var label = new Date(d.day).toLocaleDateString('en-IN', { weekday: 'short' })[0];
      return '<rect x="' + (x + bw / 2 - bwi - 2) + '" y="' + (H - pad - hc) + '" width="' + bwi + '" height="' + hc + '" rx="3" fill="var(--credit)"/>' +
        '<rect x="' + (x + bw / 2 + 2) + '" y="' + (H - pad - hp) + '" width="' + bwi + '" height="' + hp + '" rx="3" fill="var(--pay)"/>' +
        '<text x="' + (x + bw / 2) + '" y="' + (H - 6) + '" text-anchor="middle" font-size="10" fill="var(--text-3)">' + label + '</text>';
    }).join('');
    el('chart').innerHTML = '<svg viewBox="0 0 ' + W + ' ' + H + '" width="100%" role="img" aria-label="Credit vs collected, last 7 days"><line x1="' + pad + '" y1="' + (H - pad) + '" x2="' + (W - pad) + '" y2="' + (H - pad) + '" stroke="var(--line)"/>' + bars + '</svg>';
  }
  function refreshAll() { renderCustomers(); renderHistory(); renderSummary(); }

  /* --------------------------- customer modal ---------------------------- */
  async function openCustomer(id) {
    try {
      var data = await api('/api/customers/' + id);
      var c = data.customer;
      el('m-title').innerHTML = '<div class="avatar" style="background:' + avatarColor(c.name) + '">' + esc(initials(c.name)) + '</div>' +
        '<div><div class="who">' + esc(c.name) + '</div><div class="sub">' + (c.phone ? esc(c.phone) : 'no phone') + '</div></div>';
      var balCls = c.balance > 0 ? 'owe' : c.balance < 0 ? 'adv' : 'zero';
      var balLabel = c.balance > 0 ? 'Owes you' : c.balance < 0 ? 'Advance' : 'Settled';

      // Passbook: compute the running balance after each entry (oldest→newest),
      // and the taken/paid totals — so one person's history is clear even when
      // other customers' entries are interleaved in the day.
      var chrono = data.transactions.slice().reverse();
      var running = 0, totCredit = 0, totPaid = 0;
      chrono.forEach(function (t) {
        if (!t.voided) { running += (t.type === 'credit' ? t.amount : -t.amount); if (t.type === 'credit') totCredit += t.amount; else totPaid += t.amount; }
        t._bal = running;
      });
      var rows = data.transactions.map(function (t) {
        var d = new Date(t.created_at).toLocaleString('en-IN', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' });
        return '<div class="led-row' + (t.voided ? ' voided' : '') + '">' +
          '<div class="led-main"><span class="led-when">' + d + '</span> · ' + (t.type === 'credit' ? 'took' : 'paid') + (t.note ? ' <span class="note">' + esc(t.note) + '</span>' : '') + (t.voided ? ' <span class="tag-void">void</span>' : '') + '</div>' +
          '<div class="led-amt amt ' + t.type + '">' + (t.type === 'credit' ? '+' : '−') + money(t.amount).slice(1) + '</div>' +
          '<div class="led-bal">' + (t.voided ? '—' : money(t._bal)) + '</div></div>';
      }).join('') || '<p class="empty">No transactions yet.</p>';

      var settleBtn = c.balance > 0 ? '<button class="btn primary wide with-ico" id="m-settle">' + ICON.check + '<span>Settle up · ' + money(c.balance) + '</span></button>' : '';

      el('m-body').innerHTML =
        '<div class="m-bal"><div class="l">' + balLabel + '</div><div class="v ' + balCls + '">' + money(Math.abs(c.balance)) + '</div>' +
          '<div class="m-tot">Total taken ' + money(totCredit) + ' · Total paid ' + money(totPaid) + '</div></div>' +
        settleBtn +
        '<div class="consent"><div><div class="who">Payment reminders</div><div class="sub">Only sent with customer consent</div></div>' +
        '<button class="switch ' + (c.reminderConsent ? 'on' : '') + '" id="m-consent" role="switch" aria-checked="' + c.reminderConsent + '"><span></span></button></div>' +
        '<div class="m-actions">' +
          '<button class="btn ghost with-ico" id="m-remind">' + ICON.bell + '<span>Reminder</span></button>' +
          '<button class="btn ghost with-ico" id="m-csv">' + ICON.download + '<span>Statement</span></button>' +
        '</div>' +
        '<div class="ans-head" style="margin-top:16px">Ledger <span class="led-head-bal">balance →</span></div>' + rows;

      if (c.balance > 0) el('m-settle').onclick = async function () {
        var button = el('m-settle'); button.disabled = true;
        await openTransactionReview({ customerName: c.name, type: 'payment', amount: c.balance, note: 'Full balance settlement', source: 'settle', onSave: function () { openCustomer(id); } });
        button.disabled = false;
      };

      el('m-consent').onclick = async function () {
        var next = !el('m-consent').classList.contains('on');
        try { await api('/api/customers/' + id, { method: 'PATCH', body: JSON.stringify({ reminderConsent: next }) });
          el('m-consent').classList.toggle('on', next); el('m-consent').setAttribute('aria-checked', String(next)); c.reminderConsent = next; toast('Consent ' + (next ? 'enabled' : 'disabled')); renderCustomers();
        } catch (e) { toast(e.message, 'err'); }
      };
      el('m-remind').onclick = async function () {
        if (c.balance <= 0) { toast('No pending balance', 'warn'); return; }
        try {
          var r = await api('/api/customers/' + id + '/reminder?lang=' + LANG);
          if (r.whatsapp) { window.open(r.whatsapp, '_blank'); toast('Opening WhatsApp…'); }
          else { navigator.clipboard && navigator.clipboard.writeText(r.message); toast('No phone on file — message copied', 'warn'); }
        } catch (e) { toast(e.message.indexOf('consent') !== -1 ? 'Enable reminders consent first' : e.message, 'warn'); }
      };
      el('m-csv').onclick = function () { download('/api/customers/' + id + '/statement.csv', c.name + '-statement.csv'); };

      el('modal').hidden = false;
    } catch (e) { toast(e.message, 'err'); }
  }
  function closeModal() { el('modal').hidden = true; }

  /* -------------------- ledger review and approval ----------------------- */
  function closeForm() {
    if (approvalBusy || approvalUncertain) return;
    el('form-modal').hidden = true;
    var target = formReturnFocus; formReturnFocus = null;
    if (target && target.isConnected) target.focus();
  }

  function balanceDescription(balance) {
    if (balance > 0) return 'Customer owes you ' + money(balance);
    if (balance < 0) return 'Customer has an advance of ' + money(-balance);
    return 'No pending balance';
  }

  async function openTransactionReview(draft) {
    if (el('form-modal').hidden) formReturnFocus = document.activeElement;
    draft.idempotencyKey = draft.idempotencyKey || requestId();
    var amountCents = Number(draft.amount) * 100;
    if (!Number.isFinite(amountCents) || amountCents <= 0 || Number(draft.amount) > 9999999999.99 || Math.abs(Math.round(amountCents) - amountCents) > 0.000001) {
      toast('Use a positive amount with up to 2 decimal places.', 'warn');
      return;
    }
    try {
      var customers = await api('/api/customers', { cache: 'no-store' });
      var customer = customers.find(function (c) { return c.name.toLocaleLowerCase() === draft.customerName.trim().toLocaleLowerCase(); });
      draft.customerName = customer ? customer.name : draft.customerName.trim();
      draft.customerId = customer ? customer.id : null;
      draft.previousBalance = customer ? Number(customer.balance) : 0;
      draft.isNew = !customer;
      var nextBalance = draft.previousBalance + (draft.type === 'credit' ? Number(draft.amount) : -Number(draft.amount));
      var verb = draft.type === 'credit' ? 'Credit given' : 'Payment received';
      var safeNote = draft.note ? '<div class="approval-row"><span>Note</span><strong>' + esc(draft.note) + '</strong></div>' : '';
      var customerNotice = draft.isNew ? '<div class="approval-notice">New customer. Approving will create this customer in your ledger.</div>' : '';
      var source = draft.transcript ? '<p class="approval-source"><b>Heard:</b> “' + esc(draft.transcript) + '”</p>' : '';
      el('fm-title').innerHTML = draft.approvalAttempted ?
        '<div class="who">Confirm approval status</div><div class="sub">Retry safely; this will not add a duplicate entry</div>' :
        '<div class="who">Review before saving</div><div class="sub">Nothing is posted until you approve</div>';
      el('fm-body').innerHTML =
        '<div class="approval-summary">' +
          '<div class="approval-row"><span>Customer</span><strong>' + esc(draft.customerName) + '</strong></div>' +
          '<div class="approval-row"><span>Entry</span><strong>' + verb + '</strong></div>' +
          '<div class="approval-row approval-amount"><span>Amount</span><strong>' + money(draft.amount) + '</strong></div>' +
          '<div class="approval-row"><span>Balance now</span><strong>' + esc(balanceDescription(draft.previousBalance)) + '</strong></div>' +
          '<div class="approval-row approval-after"><span>After saving</span><strong>' + esc(balanceDescription(nextBalance)) + '</strong></div>' + safeNote +
        '</div>' + customerNotice + source +
        '<p id="fm-approval-error" class="approval-error" role="alert" hidden></p>' +
        '<div class="btn-row approval-actions"><button class="btn ghost" id="fm-edit">Edit details</button><button class="btn ghost" id="fm-review-cancel">Cancel</button></div>' +
        '<button class="btn primary wide" id="fm-approve">Approve &amp; save to ledger</button>';
      if (draft.approvalAttempted) {
        el('fm-edit').disabled = true; el('fm-review-cancel').disabled = true; el('fm-close').disabled = true;
        el('fm-approve').textContent = 'Retry same approval safely';
      } else el('fm-close').disabled = false;
      el('fm-edit').onclick = function () {
        if (draft.approvalAttempted) return;
        draft.idempotencyKey = requestId();
        openManualEntry(draft);
      };
      el('fm-review-cancel').onclick = function () { closeForm(); toast('Cancelled. Nothing was added.', 'warn'); };
      el('fm-approve').onclick = async function () {
        if (approvalBusy) return;
        if (!persistPendingApproval(draft)) {
          var persistError = el('fm-approval-error');
          persistError.textContent = 'Could not save a safe retry token in this browser. Nothing was sent.';
          persistError.hidden = false;
          return;
        }
        approvalBusy = true;
        approvalUncertain = true;
        draft.approvalAttempted = true;
        el('fm-close').disabled = true;
        var button = el('fm-approve');
        button.disabled = true; button.textContent = 'Saving to ledger…';
        el('fm-edit').disabled = true; el('fm-review-cancel').disabled = true;
        try {
          var result = await api('/api/transactions', { method: 'POST', headers: { 'Idempotency-Key': draft.idempotencyKey }, body: JSON.stringify({ customerName: draft.customerName, amount: draft.amount, type: draft.type, note: draft.note || '', expectedBalance: draft.previousBalance }) });
          approvalUncertain = false;
          clearPendingApproval();
          el('fm-close').disabled = false;
          var savedText = P().saved(result.customer.name, result.transaction.amount, draft.type);
          el('fm-title').innerHTML = '<div class="who">Saved to your ledger</div><div class="sub">Entry #' + esc(result.transaction.id) + '</div>';
          el('fm-body').innerHTML = '<div class="approval-summary">' +
            '<div class="approval-row"><span>Customer</span><strong>' + esc(result.customer.name) + '</strong></div>' +
            '<div class="approval-row"><span>Entry</span><strong>' + (draft.type === 'credit' ? 'Credit given' : 'Payment received') + '</strong></div>' +
            '<div class="approval-row approval-amount"><span>Amount</span><strong>' + money(result.transaction.amount) + '</strong></div>' +
            '<div class="approval-row approval-after"><span>Balance now</span><strong>' + esc(balanceDescription(result.balance)) + '</strong></div>' +
          '</div><button class="btn primary wide" id="fm-done">Done</button>';
          el('fm-done').onclick = function () { closeForm(); };
          el('fm-done').focus();
          speak(savedText); toast('Saved · ' + result.customer.name + ' · ' + money(result.transaction.amount));
          refreshAll();
          if (draft.onSave) draft.onSave();
        } catch (e) {
          var errorBox = el('fm-approval-error');
          if (errorBox) {
            errorBox.textContent = e.message + (e.status >= 500 || !e.status ? ' You can safely retry this same approval; duplicate submissions are protected.' : '');
            errorBox.hidden = false;
          }
          button.disabled = e.status === 409;
          button.textContent = e.status === 409 ? 'Balance changed · refresh before approving' : (e.status >= 500 || !e.status ? 'Retry approval safely' : 'Approve & save to ledger');
          if (e.status >= 500 || !e.status) {
            approvalUncertain = true;
            el('fm-edit').disabled = true;
            el('fm-close').disabled = true;
          } else {
            approvalUncertain = false;
            clearPendingApproval();
            draft.approvalAttempted = false;
            el('fm-edit').disabled = false;
            el('fm-close').disabled = false;
            draft.idempotencyKey = requestId();
          }
          el('fm-review-cancel').disabled = approvalUncertain;
          if (e.status === 409 && errorBox) {
            var refreshButton = document.createElement('button');
            refreshButton.className = 'btn ghost wide'; refreshButton.textContent = 'Refresh balance and review again';
            refreshButton.onclick = function () { draft.idempotencyKey = requestId(); draft.approvalAttempted = false; openTransactionReview(draft); };
            errorBox.after(refreshButton);
          }
          toast(e.message, 'err');
        } finally { approvalBusy = false; }
      };
      el('form-modal').hidden = false;
      el('fm-approve').focus();
      return true;
    } catch (e) {
      if (draft.approvalAttempted) {
        approvalUncertain = true;
        el('fm-close').disabled = true;
        el('fm-title').innerHTML = '<div class="who">Approval status needs checking</div><div class="sub">No new entry will be sent until the ledger reconnects</div>';
        el('fm-body').innerHTML = '<p class="approval-error" role="alert">Could not refresh the customer ledger. Retry to safely check the same approval.</p>' +
          '<button class="btn primary wide" id="fm-retry-check">Retry ledger check</button>';
        el('fm-retry-check').onclick = function () { openTransactionReview(draft); };
        el('form-modal').hidden = false;
        el('fm-retry-check').focus();
      } else toast('Could not refresh the customer ledger. Please try again before approving.', 'err');
      return false;
    }
  }

  async function openVoidReview(transaction) {
    if (el('form-modal').hidden) formReturnFocus = document.activeElement;
    try {
      var details = await api('/api/customers/' + transaction.customer_id);
      var customer = details.customer;
      var reverse = transaction.type === 'credit' ? -Number(transaction.amount) : Number(transaction.amount);
      var after = Number(customer.balance) + reverse;
      var when = new Date(transaction.created_at).toLocaleString('en-IN', { dateStyle: 'medium', timeStyle: 'short' });
      var receiptDetails = transaction.receiptReference ?
        '<div class="approval-row"><span>Receipt</span><strong>' + esc(transaction.receiptReference) + ' · total ' + money(transaction.receiptAmount) + '</strong></div>' +
        '<div class="approval-row"><span>Sale portion</span><strong>' + money(transaction.saleAmount) + '</strong></div>' : '';
      el('fm-title').innerHTML = '<div class="who">Review ledger correction</div><div class="sub">The original entry will remain in history</div>';
      el('fm-body').innerHTML = '<div class="approval-notice danger">This will void the selected entry and recalculate the customer balance.</div>' +
        '<div class="approval-summary">' +
          '<div class="approval-row"><span>Customer</span><strong>' + esc(customer.name) + '</strong></div>' +
          '<div class="approval-row"><span>Entry</span><strong>' + (transaction.type === 'credit' ? 'Credit given' : 'Payment received') + '</strong></div>' +
          '<div class="approval-row approval-amount"><span>Amount</span><strong>' + money(transaction.amount) + '</strong></div>' +
          receiptDetails +
          '<div class="approval-row"><span>Recorded</span><strong>' + esc(when) + '</strong></div>' +
          '<div class="approval-row"><span>Balance now</span><strong>' + esc(balanceDescription(Number(customer.balance))) + '</strong></div>' +
          '<div class="approval-row approval-after"><span>After voiding</span><strong>' + esc(balanceDescription(after)) + '</strong></div>' +
        '</div><p id="fm-approval-error" class="approval-error" role="alert" hidden></p>' +
        '<div class="btn-row approval-actions"><button class="btn ghost" id="fm-review-cancel">Keep entry</button><button class="btn danger-btn" id="fm-approve">Approve void</button></div>';
      el('fm-review-cancel').onclick = closeForm;
      el('fm-approve').onclick = async function () {
        if (approvalBusy) return;
        approvalBusy = true;
        var button = el('fm-approve'); button.disabled = true; button.textContent = 'Voiding entry…';
        el('fm-close').disabled = true;
        el('fm-review-cancel').disabled = true;
        try {
          var reversed = await api('/api/transactions/' + transaction.id, { method: 'DELETE' });
          el('fm-close').disabled = false;
          var finalBalance = reversed.voided && Number.isFinite(Number(reversed.voided.balance)) ? Number(reversed.voided.balance) : after;
          el('fm-title').innerHTML = '<div class="who">Entry voided</div><div class="sub">The change is recorded in transaction history</div>';
          el('fm-body').innerHTML = '<div class="approval-summary"><div class="approval-row"><span>Customer</span><strong>' + esc(customer.name) + '</strong></div>' +
            '<div class="approval-row"><span>Entry reversed</span><strong>' + money(transaction.amount) + ' · ' + (transaction.type === 'credit' ? 'Credit' : 'Payment') + '</strong></div>' +
            '<div class="approval-row approval-after"><span>Balance now</span><strong>' + esc(balanceDescription(finalBalance)) + '</strong></div></div>' +
            '<button class="btn primary wide" id="fm-done">Done</button>';
          el('fm-done').onclick = closeForm;
          el('fm-done').focus();
          speak('Entry voided. ' + balanceDescription(finalBalance)); toast('Entry voided · ' + customer.name);
          refreshAll();
          if (!el('receipt-desk').hidden) desk.load();
        } catch (e) {
          var errorBox = el('fm-approval-error');
          if (errorBox) { errorBox.textContent = e.message; errorBox.hidden = false; }
          button.disabled = false; button.textContent = 'Approve void'; el('fm-review-cancel').disabled = false;
          el('fm-close').disabled = false;
          toast(e.message, 'err');
        } finally { approvalBusy = false; }
      };
      el('form-modal').hidden = false;
      el('fm-approve').focus();
    } catch (e) { toast('Could not refresh this ledger entry. Refresh history and try again.', 'err'); }
  }

  async function beginUndoReview() {
    try {
      var latest = await api('/api/transactions/latest-active', { cache: 'no-store' });
      if (!latest) { toast('There is no active entry to void.', 'warn'); return; }
      await openVoidReview(latest);
    } catch (e) { toast(e.message, 'err'); }
  }

  /* -------------------- form modals (no browser prompts) ----------------- */

  function openManualEntry(prefill) {
    if (el('form-modal').hidden) formReturnFocus = document.activeElement;
    el('fm-title').innerHTML = '<div class="who">New transaction</div><div class="sub">Record a credit or payment</div>';
    el('fm-body').innerHTML =
      '<div class="field"><label for="fm-name">Customer</label><input id="fm-name" type="text" autocomplete="off" maxlength="100" list="fm-cust-list" placeholder="Name" /></div>' +
      '<datalist id="fm-cust-list"></datalist>' +
      '<div class="field"><label for="fm-amount">Amount ₹</label><input id="fm-amount" type="number" inputmode="decimal" min="0.01" max="9999999999.99" step="0.01" placeholder="0.00" /></div>' +
      '<div class="field"><label>Type</label><div class="seg fm-seg" id="fm-type"><button type="button" data-t="credit" class="active">Credit</button><button type="button" data-t="payment">Payment</button></div></div>' +
      '<div class="field"><label for="fm-note">Note</label><input id="fm-note" type="text" autocomplete="off" maxlength="500" placeholder="optional" /></div>' +
      '<div class="btn-row"><button class="btn primary" id="fm-save">Save</button><button class="btn ghost" id="fm-cancel">Cancel</button></div>';
    if (prefill) {
      el('fm-name').value = prefill.customerName || '';
      el('fm-amount').value = prefill.amount || '';
      el('fm-note').value = prefill.note || (prefill.onSave ? 'Confirmed during day close' : '');
    }
    var type = prefill && prefill.type === 'payment' ? 'payment' : 'credit';
    Array.prototype.forEach.call(el('fm-type').children, function (b) { b.classList.toggle('active', b.dataset.t === type); });
    Array.prototype.forEach.call(el('fm-type').children, function (b) {
      b.onclick = function () { type = b.dataset.t; Array.prototype.forEach.call(el('fm-type').children, function (x) { x.classList.toggle('active', x === b); }); };
    });
    // autocomplete existing customer names
    api('/api/customers').then(function (list) {
      el('fm-cust-list').innerHTML = list.map(function (c) { return '<option value="' + esc(c.name) + '"></option>'; }).join('');
    }).catch(function () {});
    el('fm-cancel').onclick = closeForm;
    el('fm-save').textContent = 'Review entry';
    el('fm-save').onclick = function () {
      var name = el('fm-name').value.trim(), amt = parseFloat(el('fm-amount').value) || 0, note = el('fm-note').value.trim();
      if (!name) { toast('Enter a customer name', 'warn'); el('fm-name').focus(); return; }
      if (!(amt > 0) || !Number.isFinite(amt) || Math.abs(Math.round(amt * 100) - amt * 100) > 0.000001) { toast('Enter an amount with up to 2 decimal places', 'warn'); el('fm-amount').focus(); return; }
      var reviewButton = el('fm-save');
      reviewButton.disabled = true; reviewButton.textContent = 'Checking balance…';
      openTransactionReview({ customerName: name, amount: amt, type: type, note: note, source: prefill && prefill.source || 'manual', transcript: prefill && prefill.transcript, onSave: prefill && prefill.onSave })
        .then(function () {
          if (el('fm-save') === reviewButton) { reviewButton.disabled = false; reviewButton.textContent = 'Review entry'; }
        });
    };
    el('form-modal').hidden = false;
    setTimeout(function () { el('fm-name').focus(); }, 60);
  }

  function openAddCustomer() {
    if (el('form-modal').hidden) formReturnFocus = document.activeElement;
    el('fm-title').innerHTML = '<div class="who">Add customer</div><div class="sub">New entry in your ledger</div>';
    el('fm-body').innerHTML =
      '<div class="field"><label for="fm-name">Name</label><input id="fm-name" type="text" autocomplete="off" placeholder="Customer name" /></div>' +
      '<div class="field"><label for="fm-phone">Phone</label><input id="fm-phone" type="tel" inputmode="numeric" maxlength="10" placeholder="optional, 10 digits" /></div>' +
      '<div class="btn-row"><button class="btn primary" id="fm-save">Add customer</button><button class="btn ghost" id="fm-cancel">Cancel</button></div>';
    el('fm-cancel').onclick = closeForm;
    el('fm-save').onclick = async function () {
      var name = el('fm-name').value.trim(), phone = el('fm-phone').value.replace(/\D/g, '');
      if (!name) { toast('Enter a name', 'warn'); el('fm-name').focus(); return; }
      el('fm-save').disabled = true;
      try {
        await api('/api/customers', { method: 'POST', body: JSON.stringify({ name: name, phone: phone || undefined }) });
        toast('Added ' + name); closeForm(); refreshAll();
      } catch (e) { toast(e.message, 'err'); el('fm-save').disabled = false; }
    };
    el('form-modal').hidden = false;
    setTimeout(function () { el('fm-name').focus(); }, 60);
  }

  /* -------------------------------- tabs --------------------------------- */
  function showTab(name) {
    if (name === 'receipts') desk.load(); else desk.clear();
    window.scrollTo(0, 0);
    Array.prototype.forEach.call(document.querySelectorAll('.tab'), function (t) { t.hidden = t.dataset.tab !== name; });
    Array.prototype.forEach.call(document.querySelectorAll('.navbtn'), function (b) { b.classList.toggle('active', b.dataset.go === name); });
    if (name !== 'home') el('answer').hidden = true;
    if (name === 'customers') renderCustomers();
    if (name === 'history') renderHistory();
    if (name === 'summary') renderSummary();
  }

  /* --------------------------------- auth -------------------------------- */
  function showLogin() { el('login').hidden = false; el('app').hidden = true; }
  function showApp() { el('login').hidden = true; el('app').hidden = false; }
  function loginErr(msg) { var e = el('login-err'); e.textContent = msg; e.hidden = !msg; }
  // Return to the phone step with a message, clearing any stale/consumed code.
  function resetToPhone(msg) {
    loginPhone = '';
    el('step-otp').hidden = true; el('step-phone').hidden = !!document.documentElement.dataset.demo;
    el('otp').value = ''; el('dev-code').hidden = true;
    loginErr(msg || '');
  }

  async function requestOtp(phone) {
    if (authBusy) return;
    authBusy = true; el('send-otp').disabled = true; loginErr('');
    try {
      var r = await api('/api/auth/request-otp', { method: 'POST', body: JSON.stringify({ phone: phone }) });
      loginPhone = r.phone;
      el('step-phone').hidden = true; el('step-otp').hidden = false; el('otp').value = ''; el('dev-code').hidden = true;
      if (r.devCode) { el('dev-code').hidden = false; el('dev-code').textContent = 'Demo code: ' + r.devCode; el('otp').value = r.devCode; }
      el('otp').focus();
    } catch (e) { loginErr(e.message); }
    finally { authBusy = false; el('send-otp').disabled = false; }
  }
  async function verifyOtp(code) {
    if (authBusy) return;
    if (!loginPhone) { resetToPhone('Please request a code first.'); return; }
    authBusy = true; el('verify-otp').disabled = true; loginErr('');
    try {
      var r = await api('/api/auth/verify-otp', { method: 'POST', body: JSON.stringify({ phone: loginPhone, code: code }) });
      token = r.token; localStorage.setItem('bl.token', token); localStorage.setItem('bl.shop', r.shop.name);
      enterApp(r.shop.name);
    } catch (e) {
      // A consumed or expired code can't be reused — send them back for a fresh one.
      if (/request an otp|expired/i.test(e.message || '')) resetToPhone('That code is no longer valid — please request a new one.');
      else loginErr(e.message);
    } finally { authBusy = false; el('verify-otp').disabled = false; }
  }
  function doLogout() {
    desk.clear();
    approvalBusy = false; approvalUncertain = false;
    el('fm-close').disabled = false;
    el('form-modal').hidden = true;
    token = null; localStorage.removeItem('bl.token');
    resetToPhone('');
    showLogin();
  }
  function enterApp(shopName) {
    el('shop-name').textContent = shopName || localStorage.getItem('bl.shop') || 'My Shop';
    showApp(); showTab(el('shop-name').textContent === 'Demo Kirana Store' ? 'receipts' : 'home'); setStatus(P().greet); checkApi(); refreshAll();
    setTimeout(function () { try { speak(P().greet); } catch (e) {} }, 500);
    setTimeout(function () {
      try {
        var saved = JSON.parse(sessionStorage.getItem('bl.pendingApproval') || 'null');
        if (saved && saved.idempotencyKey && saved.customerName && saved.approvalAttempted) {
          approvalUncertain = true;
          openTransactionReview(saved);
        }
      } catch (e) { clearPendingApproval(); }
    }, 800);
  }

  async function checkApi() {
    try { await api('/api/ready'); el('apidown').hidden = true; } catch (e) { el('apidown').hidden = false; }
  }
  function applyTheme(t) { document.documentElement.setAttribute('data-theme', t); localStorage.setItem('bl.theme', t); }

  /* ------------------------------- startup ------------------------------- */
  function init() {
    desk = createReceiptDesk({api, money, el, esc, speak, refreshAll, toast, language:()=>LANG, voice:onMicClick, mic:ICON.mic, openManualEntry, openVoidReview});
    el('rd-open').onclick = () => showTab('receipts');
    detectVoiceEngine();
    applyTheme(localStorage.getItem('bl.theme') || (matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark'));

    el('nav').innerHTML = [['home', ICON.mic, 'Speak'], ['receipts', svg('<path d="M5 3h14v18l-4-2-3 2-3-2-4 2zM8 8h8M8 12h5"/>'), 'Receipts'], ['customers', ICON.users, 'Customers'], ['history', ICON.book, 'History'], ['summary', ICON.chart, 'Summary']]
      .map(function (n) { return '<button class="navbtn' + (n[0] === 'home' ? ' active' : '') + '" data-go="' + n[0] + '"><span class="ic">' + n[1] + '</span>' + n[2] + '</button>'; }).join('');
    el('mic').innerHTML = ICON.mic;
    el('add-manual').innerHTML = ICON.plus + '<span>Manual entry</span>';
    el('add-cust').innerHTML = ICON.plus + '<span>Add customer</span>';
    el('refresh').innerHTML = ICON.refresh + '<span>Refresh</span>';
    el('logout').innerHTML = ICON.logout + '<span>Log out</span>';
    el('profile-save').onclick = saveShopProfile;

    // login wiring
    el('send-otp').onclick = function () { var p = el('phone').value.replace(/\D/g, ''); if (p.length !== 10) { loginErr('Enter a 10-digit number'); return; } requestOtp(p); };
    el('verify-otp').onclick = function () { var c = el('otp').value.trim(); if (!c) { loginErr('Enter the code'); return; } verifyOtp(c); };
    el('back-phone').onclick = function () { resetToPhone(''); };
    el('demo-login').onclick = async function () {
      if (authBusy) return;
      authBusy = true; el('demo-login').disabled = true; loginErr('');
      try {
        if (document.documentElement.dataset.demo) {
          var guest = await api('/api/auth/demo', {method:'POST'});
          token = guest.token;
          localStorage.setItem('bl.token', token);
          localStorage.setItem('bl.shop', guest.shop.name);
          enterApp(guest.shop.name);
          return;
        }
        var r = await api('/api/auth/request-otp', { method: 'POST', body: JSON.stringify({ phone: '9999999999' }) });
        if (!r.devCode) { loginErr('Demo code unavailable (OTP exposure disabled)'); return; }
        var v = await api('/api/auth/verify-otp', { method: 'POST', body: JSON.stringify({ phone: r.phone, code: r.devCode }) });
        token = v.token; localStorage.setItem('bl.token', token); localStorage.setItem('bl.shop', v.shop.name); enterApp(v.shop.name);
      } catch (e) { loginErr(e.message); }
      finally { authBusy = false; el('demo-login').disabled = false; }
    };
    el('phone').onkeydown = function (e) { if (e.key === 'Enter') el('send-otp').click(); };
    el('otp').onkeydown = function (e) { if (e.key === 'Enter') el('verify-otp').click(); };

    // app wiring
    el('mic').onclick = onMicClick;
    el('theme').onclick = function () { applyTheme(document.documentElement.getAttribute('data-theme') === 'light' ? 'dark' : 'light'); };
    Array.prototype.forEach.call(el('lang').children, function (b) {
      b.onclick = function () { LANG = b.dataset.lang; localStorage.setItem('bl.lang', LANG); Array.prototype.forEach.call(el('lang').children, function (x) { x.classList.toggle('active', x === b); }); if (el("rd-text")) desk.languageChanged(); else speak(P().greet); };
      b.classList.toggle('active', b.dataset.lang === LANG);
    });
    el('nav').onclick = function (e) { var b = e.target.closest('.navbtn'); if (b) showTab(b.dataset.go); };
    el('add-cust').onclick = openAddCustomer;
    el('add-manual').onclick = openManualEntry;
    el('fm-close').onclick = closeForm;
    el('form-modal').onclick = function (e) { if (e.target === el('form-modal')) closeForm(); };
    el('form-modal').onkeydown = function (e) {
      if (e.key === 'Escape') { e.preventDefault(); closeForm(); return; }
      if (e.key !== 'Tab') return;
      var controls = Array.prototype.slice.call(el('form-modal').querySelectorAll('button:not([disabled]),input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])'))
        .filter(function (node) { return !node.hidden && node.getClientRects().length; });
      if (!controls.length) return;
      var first = controls[0], last = controls[controls.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    };
    el('refresh').onclick = refreshAll;
    el('logout').onclick = doLogout;
    el('m-close').onclick = closeModal;
    el('modal').onclick = function (e) { if (e.target === el('modal')) closeModal(); };

    // PWA
    if ('serviceWorker' in navigator) navigator.serviceWorker.register('sw.js').catch(function () {});

    // enter app or login
    if (token) enterApp(); else showLogin();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
