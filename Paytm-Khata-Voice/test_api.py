"""Tests for login tokens, the /api/v1 routes and upload limits."""
import os
import unittest

os.environ['DB'] = ':memory:'
os.environ['DATABASE_URL'] = ''
os.environ['GEMINI_API_KEY'] = ''
os.environ['DEMO_PASSCODE'] = 'test-pass'
os.environ['AUTH_SECRET'] = 'test-secret'

from fastapi.testclient import TestClient
import app as srv


class ApiTest(unittest.TestCase):
    def setUp(self):
        self.c = TestClient(srv.app)

    def login(self):
        r = self.c.post('/api/v1/auth/login', json={'passcode': 'test-pass'})
        self.assertEqual(r.status_code, 200, r.text)
        return r.json()

    def test_health_is_public_on_both_paths(self):
        for path in ('/health', '/api/v1/health'):
            self.assertTrue(self.c.get(path).json()['ok'])

    def test_wrong_passcode_rejected(self):
        r = self.c.post('/api/v1/auth/login', json={'passcode': 'nope'})
        self.assertEqual(r.status_code, 401)

    def test_bearer_token_unlocks_v1_state(self):
        tok = self.login()
        self.assertEqual(tok['token_type'], 'bearer')
        self.assertGreater(tok['expires_in'], 0)
        fresh = TestClient(srv.app)  # no cookie
        self.assertEqual(fresh.get('/api/v1/state/t1').status_code, 401)
        r = fresh.get('/api/v1/state/t1', headers={'Authorization': 'Bearer ' + tok['token']})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()['shop'], 'Sri Lakshmi Stores')

    def test_cookie_login_still_works_for_web(self):
        self.login()
        self.assertEqual(self.c.get('/state/t1').status_code, 200)
        self.c.post('/auth/logout')
        self.c.cookies.clear()
        self.assertEqual(self.c.get('/state/t1').status_code, 401)

    def test_tampered_and_expired_tokens_rejected(self):
        tok = srv.make_token()
        body, sig = tok.split('.')
        self.assertFalse(srv.verify_token(body + '.' + sig[:-2] + 'AA'))
        self.assertFalse(srv.verify_token('garbage'))
        self.assertFalse(srv.verify_token(srv.make_token(ttl=-10)))
        self.assertTrue(srv.verify_token(tok))

    def test_token_from_other_secret_rejected(self):
        tok = srv.make_token()
        os.environ['AUTH_SECRET'] = 'rotated'
        try:
            self.assertFalse(srv.verify_token(tok))
        finally:
            os.environ['AUTH_SECRET'] = 'test-secret'

    def test_owner_action_over_v1(self):
        h = {'Authorization': 'Bearer ' + self.login()['token']}
        fresh = TestClient(srv.app)
        r = fresh.post('/api/v1/owner/t2', headers=h, json={'action': 'ask', 'q': 'Ravi took 350 on credit', 'lang': 'en'})
        self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.json()['type'], 'credit')

    def test_guided_add_customer_by_voice(self):
        h = {'Authorization': 'Bearer ' + self.login()['token']}
        c = TestClient(srv.app)
        def act(**kw):
            r = c.post('/api/v1/owner/tg', headers=h, json=kw)
            self.assertEqual(r.status_code, 200, r.text)
            return r.json()
        r = act(action='guide_customer', lang='te')
        self.assertEqual(r['guide']['step'], 'name')
        steps = []
        for q in ['గణేష్ రెడ్డి', 'తొమ్మిది ఎనిమిది ఏడు ఆరు ఐదు', 'నాలుగు మూడు రెండు ఒకటి సున్నా', 'అవును', 'అవును']:
            r = act(action='ask', q=q, lang='te'); steps.append(r['guide']['step'])
        self.assertEqual(steps, ['phone', 'phone', 'phone_check', 'consent', 'review'])
        self.assertEqual((r['name'], r['phone'], r['agree']), ('Ganesh Reddy', '9876543210', True))
        st = c.get('/api/v1/state/tg', headers=h).json()
        self.assertEqual(st['pending']['pending_id'], r['pending_id'])
        done = act(action='save', pending_id=r['pending_id'], phone='9876543210', agree=True)
        self.assertTrue(done['created'])
        self.assertEqual(done['consent'], 1)
        # Cancel in the middle leaves nothing behind
        act(action='guide_customer', lang='en'); act(action='ask', q='Asha', lang='en')
        act(action='cancel', lang='en')
        self.assertIsNone(c.get('/api/v1/state/tg', headers=h).json()['pending'])
        r = act(action='ask', q='What does Priya Sharma owe?', lang='en')
        self.assertNotIn('guide', r)

    def test_oversized_audio_rejected(self):
        h = {'Authorization': 'Bearer ' + self.login()['token']}
        big = b'\0' * (srv.MAX_AUDIO_BYTES + 1)
        r = TestClient(srv.app).post('/api/v1/voice/sarvam/t3', headers=h, files={'audio': ('a.wav', big, 'audio/wav')})
        self.assertEqual(r.status_code, 413)

    def test_short_language_code_sent_to_sarvam_as_full_code(self):
        import sarvam_voice
        seen = {}
        async def fake_stt(audio, name, lang):
            seen['lang'] = lang
            return '', lang, 1.0
        orig = sarvam_voice.sarvam_stt
        sarvam_voice.sarvam_stt = fake_stt
        try:
            h = {'Authorization': 'Bearer ' + self.login()['token']}
            r = TestClient(srv.app).post('/api/v1/voice/sarvam/t4', headers=h, data={'lang': 'te'},
                                         files={'audio': ('a.wav', b'0' * 100, 'audio/wav')})
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(seen['lang'], 'te-IN')
        finally:
            sarvam_voice.sarvam_stt = orig

    def test_state_lists_every_customer_balance(self):
        h = {'Authorization': 'Bearer ' + self.login()['token']}
        st = TestClient(srv.app).get('/api/v1/state/t5?cid=1', headers=h).json()
        ramesh = next(c for c in st['customers'] if c['id'] == 1)
        self.assertEqual(ramesh['due'], st['balance']['total'])
        self.assertIn('waiting', ramesh)
        self.assertTrue(st['total_due'].startswith('₹'))

    def test_qr_join_then_owner_approves(self):
        h = {'Authorization': 'Bearer ' + self.login()['token']}
        owner = TestClient(srv.app)
        url = owner.get('/api/v1/join-link/j1', headers=h).json()['url']
        token = url.rsplit('/', 1)[1]
        public = TestClient(srv.app)
        self.assertEqual(public.get('/join/' + token).status_code, 200)
        self.assertEqual(public.get('/join/not-a-real-token').status_code, 404)
        self.assertEqual(public.post('/api/join/not-a-real-token', json={}).status_code, 404)
        # Bad input is refused, consent is required
        self.assertEqual(public.post('/api/join/' + token, json={'name': 'Mohan Das', 'phone': '12345', 'agree': True}).status_code, 400)
        self.assertEqual(public.post('/api/join/' + token, json={'name': 'Mohan Das', 'phone': '9876501234', 'agree': False}).status_code, 400)
        # Existing customer's number is recognised
        self.assertTrue(public.post('/api/join/' + token, json={'name': 'Asha Rao', 'phone': '9000000001', 'agree': True}).json().get('already'))
        r = public.post('/api/join/' + token, json={'name': 'Mohan Das', 'phone': '+91 98765 01234', 'lang': 'te', 'agree': True}).json()
        self.assertTrue(r.get('ok'))
        self.assertTrue(public.post('/api/join/' + token, json={'name': 'Mohan Das', 'phone': '9876501234', 'agree': True}).json().get('pending'))
        st = owner.get('/api/v1/state/j1', headers=h).json()
        req = next(j for j in st['join_requests'] if j['phone'] == '9876501234')
        a = owner.post('/api/v1/owner/j1', headers=h, json={'action': 'approve_join', 'rid': req['id']}).json()
        self.assertTrue(a.get('created'))
        c = next(c for c in owner.get('/api/v1/state/j1', headers=h).json()['customers'] if c['id'] == a['customer_id'])
        self.assertEqual((c['name'], c['consent'], c['lang']), ('Mohan Das', 1, 'te'))
        self.assertEqual(owner.post('/api/v1/owner/j1', headers=h, json={'action': 'approve_join', 'rid': req['id']}).status_code, 400)

    def test_qr_join_reject_and_rate_limit(self):
        h = {'Authorization': 'Bearer ' + self.login()['token']}
        owner = TestClient(srv.app)
        token = owner.get('/api/v1/join-link/j2', headers=h).json()['url'].rsplit('/', 1)[1]
        srv._RATE.clear()
        public = TestClient(srv.app)
        public.post('/api/join/' + token, json={'name': 'Spam One', 'phone': '9811111111', 'agree': True})
        rid = next(j['id'] for j in owner.get('/api/v1/state/j2', headers=h).json()['join_requests'] if j['phone'] == '9811111111')
        owner.post('/api/v1/owner/j2', headers=h, json={'action': 'reject_join', 'rid': rid})
        self.assertFalse(any(j['id'] == rid for j in owner.get('/api/v1/state/j2', headers=h).json()['join_requests']))
        codes = [public.post('/api/join/' + token, json={'name': 'Spam', 'phone': f'98222222{i:02d}', 'agree': True}).status_code for i in range(6)]
        self.assertIn(429, codes)
        srv._RATE.clear()

    def test_risk_list_has_plain_facts(self):
        h = {'Authorization': 'Bearer ' + self.login()['token']}
        self.assertEqual(TestClient(srv.app).get('/api/v1/risk/r1').status_code, 401)
        r = TestClient(srv.app).get('/api/v1/risk/r1', headers=h).json()
        self.assertTrue(r['advisory'])
        top = r['customers'][0]
        self.assertIn(top['label'], ('OK', 'Watch', 'Pause new credit'))
        for k in ('oldest_unpaid_days', 'last_payment_days', 'late_count', 'repaid_pct', 'outstanding'):
            self.assertIn(k, top['facts'])
        scores = [c['score'] for c in r['customers']]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_collections_agent_plans_and_respects_rules(self):
        h = {'Authorization': 'Bearer ' + self.login()['token']}
        c = TestClient(srv.app)
        self.assertEqual(c.get('/api/v1/collections/c1').status_code, 401)
        r = c.get('/api/v1/collections/c1?lang=te', headers=h).json()
        self.assertTrue(r['plan'], r)
        self.assertIn('గుర్తు', r['say'])
        top = r['plan'][0]
        for k in ('name', 'due', 'tone', 'message', 'wa_url', 'lang'):
            self.assertIn(k, top)
        self.assertNotIn('phone', top)                       # number only inside the WhatsApp link
        self.assertTrue(top['wa_url'].startswith('https://wa.me/91'))
        self.assertIn(top['due'], top['message'])
        prios = [x['priority'] for x in r['plan']]
        self.assertEqual(prios, sorted(prios, reverse=True))
        # Customers without consent are never in the plan
        no_consent = {x['name'] for x in r['skipped'] if x['why'] == 'no_consent'}
        self.assertFalse(no_consent & {x['name'] for x in r['plan']})
        # No UPI ID configured -> no made-up pay link
        self.assertFalse(r['upi'])
        self.assertNotIn('upi://', top['message'])
        # Sending is recorded; a second reminder within 3 days is refused and the customer drops out of the plan
        ok = c.post('/api/v1/owner/c1', headers=h, json={'action': 'reminder_sent', 'cid': top['customer_id'], 'tone': top['tone']})
        self.assertEqual(ok.status_code, 200, ok.text)
        again = c.post('/api/v1/owner/c1', headers=h, json={'action': 'reminder_sent', 'cid': top['customer_id'], 'tone': top['tone']})
        self.assertEqual(again.status_code, 400)
        r2 = c.get('/api/v1/collections/c1', headers=h).json()
        self.assertNotIn(top['customer_id'], [x['customer_id'] for x in r2['plan']])
        self.assertIn(top['customer_id'], [x['customer_id'] for x in r2['skipped'] if x['why'] == 'recent'])
        self.assertGreaterEqual(r2['report']['reminded'], r['report']['reminded'] + 1)

    def test_collections_agent_learns_and_measures(self):
        import time as _t
        from ledger import Ledger, DAY
        l = Ledger(srv.db)
        p = l.collections_plan()['plan']
        cid = next(x['customer_id'] for x in p if x['tone'] != 'firm') if any(x['tone'] != 'firm' for x in p) else None
        now = _t.time()
        if cid:
            with srv.db:
                l.record_reminder(cid, 'gentle', now=now - 8 * DAY)
                l.record_reminder(cid, 'gentle', now=now - 4 * DAY)
            again = next(x for x in l.collections_plan(now=now)['plan'] if x['customer_id'] == cid)
            self.assertEqual((again['ignored'], again['tone']), (2, 'firm'))   # ignored twice -> firmer
        # A payment after a reminder counts as collected
        some = l.collections_plan(now=now)['plan'][0]['customer_id']
        with srv.db:
            l.record_reminder(some, 'gentle', now=now - 2 * DAY)
            l.insert(some, 'payment', 20000, now - DAY, 'CONFIRMED', actor='system')
        rep = l.collections_report(now=now)
        self.assertGreaterEqual(rep['paid'], 1)
        self.assertNotEqual(rep['collected'], '₹0')

    def test_upi_link_only_when_configured(self):
        os.environ['UPI_VPA'] = 'shop@demo'
        try:
            url = srv.upi_link('Sri Lakshmi Stores', 35000)
            self.assertTrue(url.startswith('upi://pay?pa=shop%40demo'))
            self.assertIn('am=350.00', url)
        finally:
            os.environ.pop('UPI_VPA')
        self.assertIsNone(srv.upi_link('Sri Lakshmi Stores', 35000))

    def test_postgres_row_unpacks_values_like_sqlite(self):
        from db_compat import DictRow
        row = DictRow({'name': 'Sri Lakshmi Stores', 'cash': 1})
        shop, cash = row
        self.assertEqual((shop, cash), ('Sri Lakshmi Stores', 1))
        self.assertEqual((row[0], row['name']), ('Sri Lakshmi Stores', 'Sri Lakshmi Stores'))
        self.assertEqual(dict(row), {'name': 'Sri Lakshmi Stores', 'cash': 1})
        self.assertEqual(list(row.keys()), ['name', 'cash'])

    def test_postgres_sql_escapes_literal_percent(self):
        from db_compat import prepare_sql
        q = "SELECT * FROM t WHERE (?='' OR name LIKE '%'||?||'%')"
        self.assertEqual(prepare_sql(q, True), "SELECT * FROM t WHERE (%s='' OR name LIKE '%%'||%s||'%%')")
        self.assertEqual(prepare_sql("SELECT '50%'", False), "SELECT '50%'")

    def test_openapi_lists_v1_routes(self):
        paths = self.c.get('/openapi.json').json()['paths']
        for p in ('/api/v1/auth/login', '/api/v1/state/{sid}', '/api/v1/owner/{sid}', '/api/v1/link/{token}', '/api/v1/voice/sarvam/{sid}'):
            self.assertIn(p, paths)


if __name__ == '__main__':
    unittest.main()
