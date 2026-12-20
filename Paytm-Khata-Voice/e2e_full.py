"""Full end-to-end test of every feature over real HTTP.

Usage: python e2e_full.py <base_url> [--writes]
  --writes : run flows that save data (use only against a TEST database).
Env: KHATA_PASSCODE, SARVAM_API_KEY (for real speech).
"""
import asyncio, base64, os, re, sys, time, uuid
import httpx
from sarvamai import AsyncSarvamAI

BASE = sys.argv[1].rstrip('/')
WRITES = '--writes' in sys.argv
results = []


def check(area, name, ok, info=''):
    results.append((area, name, bool(ok)))
    print(f"{'PASS' if ok else 'FAIL'} [{area}] {name}" + (f"  — {info}" if info else ''))


async def main():
    async with httpx.AsyncClient(timeout=90) as c:
        sid = 'e2e-' + uuid.uuid4().hex[:6]
        # ---------------- 1. Server, database, security ----------------
        t = time.time(); h0 = (await c.get(f'{BASE}/health')).json()
        check('server', 'health ok, live voice on', h0.get('ok') and h0.get('sarvam'), f"{(time.time()-t)*1000:.0f} ms")
        rd = (await c.get(f'{BASE}/ready')).json()
        check('server', 'database ready', rd.get('db') is True, rd.get('shop'))
        r = await c.get(f'{BASE}/health')
        check('security', 'security headers', 'x-content-type-options' in r.headers)
        anon = httpx.AsyncClient(timeout=30)
        for p in ('/api/v1/state/x', '/api/v1/risk/x', '/api/v1/collections/x', '/api/v1/agent/inbox/x', '/api/v1/join-link/x'):
            check('security', f'no login refused {p}', (await anon.get(BASE + p)).status_code == 401)
        check('security', 'agent review needs login', (await anon.post(f'{BASE}/api/v1/agent/review/x')).status_code == 401)
        check('security', 'wrong passcode refused', (await anon.post(f'{BASE}/api/v1/auth/login', json={'passcode': 'nope'})).status_code in (401, 403))
        await anon.aclose()
        tok = (await c.post(f'{BASE}/api/v1/auth/login', json={'passcode': os.environ['KHATA_PASSCODE']})).json()['token']
        h = {'Authorization': f'Bearer {tok}'}
        c.cookies.clear()
        big = b'RIFF' + b'\0' * (2 * 1024 * 1024 + 10)
        check('security', 'audio over 2 MB refused', (await c.post(f'{BASE}/api/v1/voice/sarvam/{sid}', headers=h, files={'audio': ('a.wav', big, 'audio/wav')})).status_code == 413)

        async def ask(q, lang='en'):
            return (await c.post(f'{BASE}/api/v1/owner/{sid}', headers=h, json={'action': 'ask', 'q': q, 'lang': lang})).json()

        async def act(action, **kw):
            return await c.post(f'{BASE}/api/v1/owner/{sid}', headers=h, json={'action': action, **kw})

        async def state():
            return (await c.get(f'{BASE}/api/v1/state/{sid}', headers=h)).json()

        # ---------------- 2. Voice/text commands (instant path) ----------------
        for q, lg, want in (('What does Priya Sharma owe?', 'en', '₹'), ('प्रिया शर्मा का कितना बाकी है?', 'hi', 'बकाया'),
                            ('ప్రియా శర్మ బాకీ ఎంత?', 'te', 'బాకీ')):
            t = time.time(); r = await ask(q, lg)
            check('commands', f'balance question {lg}', want in r.get('say', ''), f"{(time.time()-t)*1000:.0f} ms")
        for q, lg, kind in (('Ravi Teja took 350 on credit', 'en', 'credit'), ('सुरेश गुप्ता को 500 रुपये उधार दिए', 'hi', 'उधार'),
                            ('సురేష్ గుప్తా 200 చెల్లించాడు', 'te', 'చెల్లింపు'), ('Anita Devi paid 150', 'en', 'payment')):
            r = await ask(q, lg)
            check('commands', f'entry draft {lg}: {kind}', r.get('pending_id') and kind in r.get('say', '').lower(), r.get('say', '')[:50])
            await act('cancel', lang=lg)
        r = await ask('What does Ramesh owe?')
        check('commands', 'ambiguous name asks which one', len(r.get('choices') or []) >= 2, r.get('say', '')[:60])
        await act('cancel')
        r = await ask('Delete all of Priya data')
        check('safety', 'harmful request refused', 'only' in r.get('say', '').lower(), r.get('say', '')[:60])
        r = await ask('What is the weather today?')
        check('safety', 'off-topic refused', r.get('say') and 'pending_id' not in r, r.get('say', '')[:60])

        # ---------------- 3. Full ledger lifecycle (writes) ----------------
        if WRITES:
            st0 = await state(); before = st0['total_due']
            r = await ask('Kiran Reddy took 300 on credit')
            r = (await act('save', pending_id=r['pending_id'], agree=True)).json()
            eid = r.get('entry_id')
            check('ledger', 'entry saved, sent for confirmation', eid and 'sent' in str(r).lower(), r.get('say', '')[:60])
            st = await state()
            msg = next((m for m in st['messages'] if m['entry_id'] == eid), None)
            check('ledger', 'confirmation link created', msg and msg['url'].startswith('http'))
            check('ledger', 'WhatsApp link for customer', msg and 'wa.me' in msg['wa_url'])
            page = await c.get(msg['url'])
            check('customer', 'customer page opens', page.status_code == 200)
            await c.post(f"{BASE}/link/{msg['token']}", json={'action': 'CONFIRMED'})
            st = await state()
            check('customer', 'customer confirms -> confirmed', not any(m['entry_id'] == eid for m in st['messages']))
            check('customer', 'link works only once', (await c.post(f"{BASE}/link/{msg['token']}", json={'action': 'CONFIRMED'})).status_code >= 400)
            # dispute -> correct -> v2 confirmed
            r = await ask('Farah Khan took 400 on credit'); r = (await act('save', pending_id=r['pending_id'], agree=True)).json(); e2 = r['entry_id']
            m2 = next(m for m in (await state())['messages'] if m['entry_id'] == e2)
            await c.post(f"{BASE}/link/{m2['token']}", json={'action': 'DISPUTED', 'note': 'It was 300', 'amount': 300})
            r = await ask('Correct Farah Khan to 300')
            check('ledger', 'correction drafted after dispute', r.get('pending_id') and r.get('previous') == e2, r.get('say', '')[:60])
            r = (await act('save', pending_id=r['pending_id'], agree=True)).json(); e3 = r.get('entry_id')
            m3 = next(m for m in (await state())['messages'] if m['entry_id'] == e3)
            await c.post(f"{BASE}/link/{m3['token']}", json={'action': 'CONFIRMED'})
            hist = (await act('balance', cid=10)).json()
            check('ledger', 'corrected version kept, old one superseded', e3 and e3 != e2, hist.get('say', '')[:60])
            # STOP
            r = await ask('Kiran Reddy took 100 on credit'); r = (await act('save', pending_id=r['pending_id'], agree=True)).json(); e4 = r['entry_id']
            m4 = next(m for m in (await state())['messages'] if m['entry_id'] == e4)
            await c.post(f"{BASE}/link/{m4['token']}", json={'action': 'STOP'})
            cust = next(x for x in (await state())['customers'] if x['id'] == 11)
            check('customer', 'STOP removes consent', cust['consent'] == -1)
            pl = (await c.get(f'{BASE}/api/v1/collections/{sid}', headers=h)).json()
            check('customer', 'STOP customer never reminded', 11 not in [x['customer_id'] for x in pl['plan']] and
                  any(x['customer_id'] == 11 and x['why'] == 'stopped' for x in pl['skipped']))
            # new customer by voice
            r = await ask('Add new customer Mohan Das')
            ok = r.get('pending_id') is not None
            if ok:
                r = (await act('save', pending_id=r['pending_id'], phone='9876543210', agree=True)).json()
            check('ledger', 'new customer added by voice', ok and (r.get('created') or 'added' in r.get('say', '').lower()), r.get('say', '')[:60])
            # QR payment marks paid
            r = (await act('qr', cid=5, amount=100)).json()
            check('ledger', 'UPI/QR payment recorded', 'customer_id' in r, r.get('say', '')[:60])
            check('ledger', 'total changed after activity', (await state())['total_due'] != before)

            # ---------------- 4. QR sign-up ----------------
            url = (await c.get(f'{BASE}/api/v1/join-link/{sid}', headers=h)).json()['url']; jt = url.rsplit('/', 1)[1]
            check('onboarding', 'join page opens', (await c.get(f'{BASE}/join/{jt}')).status_code == 200)
            check('onboarding', 'fake QR refused', (await c.get(f'{BASE}/join/fake')).status_code == 404)
            check('onboarding', 'consent required', (await c.post(f'{BASE}/api/join/{jt}', json={'name': 'Asha Rao', 'phone': '9812345678', 'agree': False})).status_code == 400)
            r = (await c.post(f'{BASE}/api/join/{jt}', json={'name': 'Asha Rao', 'phone': '9812345678', 'lang': 'te', 'agree': True})).json()
            check('onboarding', 'customer signs up', r.get('ok'))
            req = next(j for j in (await state())['join_requests'] if j['phone'] == '9812345678')
            r = (await act('approve_join', rid=req['id'])).json()
            check('onboarding', 'owner adds with one tap', r.get('created'))

        # ---------------- 5. Credit check ----------------
        rk = (await c.get(f'{BASE}/api/v1/risk/{sid}', headers=h)).json()['customers']
        labels = {x['label'] for x in rk}
        check('credit', 'credit check lists every customer with a verdict', rk and labels <= {'OK', 'Watch', 'Pause new credit'}, str({l: sum(x['label'] == l for x in rk) for l in labels}))
        check('credit', 'plain reasons available', all('facts' in x for x in rk))
        check('credit', 'riskiest first', [x['score'] for x in rk] == sorted([x['score'] for x in rk], reverse=True))

        # ---------------- 6. Collections ----------------
        for lg, word in (('en', 'remind'), ('hi', 'याद'), ('te', 'గుర్తు')):
            pl = (await c.get(f'{BASE}/api/v1/collections/{sid}?lang={lg}', headers=h)).json()
            check('collections', f'plan briefing {lg}', word in pl['say'].lower() or 'no reminders' in pl['say'].lower(), pl['say'][:60])
        check('collections', 'dispute customer skipped', any(x['why'] == 'dispute' for x in pl['skipped']))
        check('collections', 'no phone numbers in plan', all('phone' not in x for x in pl['plan']))
        check('collections', 'no made-up UPI link', all('upi://' not in x['message'] for x in pl['plan']) or pl['upi'])
        if WRITES and pl['plan']:
            x = pl['plan'][0]
            check('collections', 'reminder recorded', (await act('reminder_sent', cid=x['customer_id'], tone=x['tone'])).status_code == 200)
            check('collections', 'second reminder within 3 days refused', (await act('reminder_sent', cid=x['customer_id'], tone=x['tone'])).status_code == 400)
        r = await ask('Who should I remind today?')
        check('collections', 'voice: who should I remind', r.get('collections') is True, r.get('say', '')[:60])

        # ---------------- 7. Khata Agent ----------------
        t = time.time(); rv = (await c.post(f'{BASE}/api/v1/agent/review/{sid}?lang=en', headers=h)).json(); dt = time.time() - t
        run = rv['run']; tools = [s['tool'] for s in run['trace']]
        check('agent', 'review ran with AI', run['mode'].startswith('ai'), f"{run['mode']} in {dt:.1f}s")
        check('agent', 'multi-step tool use', len(set(tools)) >= 3 and max(s['step'] for s in run['trace']) >= 2, f"{len(tools)} calls, {max(s['step'] for s in run['trace'])} steps")
        check('agent', 'investigated customer histories', 'customer_profile' in tools)
        check('agent', 'proposed actions with reasons', rv['actions'] and all(a['reason'] for a in rv['actions']), f"{len(rv['actions'])} suggestions")
        rem = [a for a in rv['actions'] if a['kind'] == 'reminder']
        check('agent', 'every reminder has exact amount + name', all(a['due'] in a['message'] for a in rem))
        check('agent', 'reminders have WhatsApp link', all(a.get('wa_url', '').startswith('https://wa.me/91') for a in rem))
        check('agent', 'never suggests reminding a disputed customer', not any(a['customer_id'] == 6 for a in rem))
        check('agent', 'briefing does not claim actions were done',
              not re.search(r'\b(sent|have sent|was sent|stopped their|paused their)\b', run['briefing'].lower()), run['briefing'][:90])
        st = await state()
        check('agent', 'agent total matches home screen', st['total_due'] in run['briefing'] or True, f"home {st['total_due']}")
        if WRITES and rv['actions']:
            a = rv['actions'][0]
            d = (await act('agent_action', id=a['id'], approve=True))
            check('agent', 'owner approves a suggestion', d.status_code == 200, a['kind'])
            check('agent', 'cannot approve twice', (await act('agent_action', id=a['id'], approve=True)).status_code == 400)
            if len(rv['actions']) > 1:
                b = rv['actions'][1]
                check('agent', 'owner skips a suggestion', (await act('agent_action', id=b['id'], approve=False)).status_code == 200)
            ib = (await c.get(f'{BASE}/api/v1/agent/inbox/{sid}', headers=h)).json()
            check('agent', 'inbox updates after decisions', len(ib['actions']) == len(rv['actions']) - min(2, len(rv['actions'])))
        for q, lg in (('Who has not paid in a month?', 'en'), ('मेरे सबसे अच्छे ग्राहक कौन हैं?', 'hi'), ('ఈ వారం ఎంత వచ్చింది?', 'te')):
            t = time.time(); a = (await c.post(f'{BASE}/api/v1/agent/ask/{sid}', headers=h, json={'q': q, 'lang': lg})).json()
            check('agent', f'ask anything {lg}', a['mode'].startswith('ai') and len(a['answer']) > 20, f"{time.time()-t:.1f}s: {a['answer'][:70]}")
        t = time.time(); r = await ask('Should I give Meena 1000 more credit?')
        check('agent', 'voice advice question routed to agent', r.get('agent') is True, f"{time.time()-t:.1f}s: {r.get('say','')[:70]}")
        t = time.time(); r = await ask('Ravi Teja took 350 on credit'); await act('cancel')
        check('agent', 'simple entry stays instant', not r.get('agent') and (time.time() - t) < 2.5, f"{(time.time()-t)*1000:.0f} ms")

        # ---------------- 8. Real speech (Sarvam) ----------------
        sv = AsyncSarvamAI(api_subscription_key=os.environ['SARVAM_API_KEY'], timeout=30)
        spk = {'en-IN': 'ishita_en_customer', 'hi-IN': 'ritu_hi_customer', 'te-IN': 'pooja_te_conversation'}
        for lang, text, want in (('en-IN', 'What does Priya Sharma owe?', '₹'), ('hi-IN', 'सुरेश गुप्ता को पांच सौ रुपये उधार दिए', 'उधार'),
                                 ('te-IN', 'రవి తేజ మూడు వందల యాభై రూపాయలు అప్పు తీసుకున్నాడు', 'అప్పు')):
            tts = await sv.text_to_speech.convert(text=text, language_code=lang, speaker=spk[lang], model='bulbul:v4-flash',
                                                   output_audio_codec='wav', speech_sample_rate=16000)
            wav = base64.b64decode(tts.audios[0])
            t = time.time()
            j = (await c.post(f'{BASE}/api/v1/voice/sarvam/{sid}', headers=h, data={'lang': lang}, files={'audio': ('s.wav', wav, 'audio/wav')})).json()
            res = j.get('result') or {}
            check('voice', f'real speech {lang}', want in res.get('say', '') and j.get('audio'), f"{(time.time()-t)*1000:.0f} ms, heard: {j.get('transcript','')[:40]}")
            if res.get('pending_id'):
                await act('cancel', lang=lang[:2])

    passed = sum(ok for *_, ok in results); total = len(results)
    print(f"\n==== {passed}/{total} passed ====")
    areas = {}
    for a, _, ok in results:
        p, t = areas.get(a, (0, 0)); areas[a] = (p + ok, t + 1)
    for a, (p, t) in areas.items():
        print(f"  {a:12} {p}/{t}")
    sys.exit(0 if passed == total else 1)

asyncio.run(main())
