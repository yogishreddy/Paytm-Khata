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
