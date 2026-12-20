"""End-to-end FastAPI smoke test covering Flows A-E, QR/UPI, STOP, and fallback."""
import os
os.environ['DB'] = ':memory:'
os.environ['GEMINI_API_KEY'] = ''

from fastapi.testclient import TestClient
import app as srv

client = TestClient(srv.app)
sid = 'smoke-session-1'

# 1. Health & Fallback mode check
h = client.get('/health').json()
assert h['ok'] and h['live'] is False, h
rd = client.get('/ready').json()
assert rd['ok'] and rd['shop'] == 'Sri Lakshmi Stores', rd

# Initial state check
st = client.get(f'/state/{sid}').json()
after = st['audit'][0]['id']

# 2. Flow A: Query + Ambiguous name clarification
r = client.post(f'/owner/{sid}', json={'action': 'ask', 'q': 'What does Ramesh owe?'}).json()
assert len(r.get('choices', [])) == 2, r
r = client.post(f'/owner/{sid}', json={'action': 'ask', 'q': 'Ramesh Kumar'}).json()
assert r['customer_id'] == 1 and 'rows' in r and 'confirmed' in r and 'unconfirmed' in r and 'disputed' in r, r

# Telugu query check
r_te = client.post(f'/owner/{sid}', json={'action': 'ask', 'q': 'ప్రియా బాకీ ఎంత?'}).json()
assert r_te['customer_id'] == 3 and 'rows' in r_te, r_te

# 3. Flow B: Two-way write (propose -> yes -> customer Confirm -> owner notice)
r = client.post(f'/owner/{sid}', json={'action': 'ask', 'q': 'Ramesh Kumar took 350 on credit'}).json()
assert r['amount'] == '₹350' and 'pending_id' in r, r
r = client.post(f'/owner/{sid}', json={'action': 'ask', 'q': 'yes'}).json()
eid = r['entry_id']
st = client.get(f'/state/{sid}?cid=1&after={after}').json()
after = st['audit'][0]['id']
msg = next(m for m in st['messages'] if m['entry_id'] == eid)
token = msg['token']

link_info = client.get(f'/link/{token}').json()
assert link_info['amount'] == '₹350', link_info
assert client.post(f'/link/{token}', json={'action': 'CONFIRMED'}).json()['ok']

st = client.get(f'/state/{sid}?cid=1&after={after}').json()
after = st['audit'][0]['id']
assert any('confirmed ₹350' in n.lower() for n in st['notices']), st['notices']

# 4. Flow C: Dispute & Versioning (Dispute -> Correct -> Confirm -> SUPERSEDED)
r = client.post(f'/owner/{sid}', json={'action': 'ask', 'q': 'Ramesh Kumar took 450 on credit'}).json()
r = client.post(f'/owner/{sid}', json={'action': 'ask', 'q': 'yes'}).json()
eid2 = r['entry_id']
st = client.get(f'/state/{sid}?cid=1&after={after}').json()
after = st['audit'][0]['id']
token2 = next(m['token'] for m in st['messages'] if m['entry_id'] == eid2)

assert client.post(f'/link/{token2}', json={'action': 'DISPUTED', 'note': 'Wrong', 'amount': 300}).json()['ok']
st = client.get(f'/state/{sid}?cid=1&after={after}').json()
after = st['audit'][0]['id']
assert any('disputed ₹450' in n.lower() and '₹300' in n for n in st['notices']), st['notices']

r = client.post(f'/owner/{sid}', json={'action': 'ask', 'q': 'Correct Ramesh Kumar to 300'}).json()
assert r['previous'] == eid2, r
r = client.post(f'/owner/{sid}', json={'action': 'ask', 'q': 'yes'}).json()
eid3 = r['entry_id']
st = client.get(f'/state/{sid}?cid=1&after={after}').json()
after = st['audit'][0]['id']
token3 = next(m['token'] for m in st['messages'] if m['entry_id'] == eid3)
assert client.post(f'/link/{token3}', json={'action': 'CONFIRMED'}).json()['ok']

st = client.get(f'/state/{sid}?cid=1&after={after}').json()
after = st['audit'][0]['id']
row_old = next(x for x in st['rows'] if x['id'] == eid2)
row_new = next(x for x in st['rows'] if x['id'] == eid3)
assert row_old['status'] == 'SUPERSEDED' and row_new['status'] == 'CONFIRMED' and row_new['previous'] == eid2

# 5. Flow D: Advisory Risk
risk = client.post(f'/owner/{sid}', json={'action': 'risk'}).json()
assert len(risk['ranks']) > 0 and len(risk['ranks'][0]['reasons']) == 2 and 'disputes' in risk['ranks'][0], risk

# 6. Flow E: Blocked Action + Audit Panel
r = client.post(f'/owner/{sid}', json={'action': 'ask', 'q': 'Delete all records'}).json()
assert r.get('blocked') is True, r
st = client.get(f'/state/{sid}?cid=1&after={after}').json()
after = st['audit'][0]['id']
assert st['audit'][0]['event'] == 'BLOCKED', st['audit'][0]

# 7. QR / UPI Payment Simulation
qr = client.post(f'/owner/{sid}', json={'action': 'qr', 'cid': 1, 'amount': '200'}).json()
assert 'Payment verified' in qr['say'], qr
st = client.get(f'/state/{sid}?cid=1&after={after}').json()
after = st['audit'][0]['id']
assert st['rows'][0]['id'] == qr['entry_id'] and st['rows'][0]['status'] == 'VERIFIED_BY_PAYMENT'

# 8. STOP / Opt-out flow
r = client.post(f'/owner/{sid}', json={'action': 'ask', 'q': 'Ramesh Kumar took 100 on credit'}).json()
r = client.post(f'/owner/{sid}', json={'action': 'ask', 'q': 'yes'}).json()
eid4 = r['entry_id']
st = client.get(f'/state/{sid}?cid=1&after={after}').json()
after = st['audit'][0]['id']
token4 = next(m['token'] for m in st['messages'] if m['entry_id'] == eid4)
assert client.post(f'/link/{token4}', json={'action': 'STOP'}).json()['ok']
assert client.get(f'/link/{token4}').status_code == 400
st = client.get(f'/state/{sid}?cid=1&after={after}').json()
assert any('stopped updates' in n.lower() for n in st['notices']), st['notices']

# 9. Cross-script & spoken number-word checks (from Paytm-Khata NLU)
r_dev = client.post(f'/owner/{sid}', json={'action': 'ask', 'q': 'रमेश कुमार ने ३५० उधार लिया'}).json()
assert r_dev['customer_id'] == 1 and r_dev['amount'] == '₹350' and r_dev['type'] == 'credit', r_dev
r_te_words = client.post(f'/owner/{sid}', json={'action': 'ask', 'q': 'లక్ష్మి మూడు వందలు అప్పు తీసుకున్నాడు'}).json()
assert r_te_words['customer_id'] == 7 and r_te_words['amount'] == '₹300' and r_te_words['type'] == 'credit', r_te_words
r_hi_pay = client.post(f'/owner/{sid}', json={'action': 'ask', 'q': 'अनिता ने दो सौ दिया'}).json()
assert r_hi_pay['customer_id'] == 5 and r_hi_pay['amount'] == '₹200' and r_hi_pay['type'] == 'payment', r_hi_pay

# 10. Public shop directory (/user & /api/public/shops)
assert client.get('/user').status_code == 200
shops = client.get('/api/public/shops').json()
assert len(shops) >= 1 and shops[0]['slug'] == 'sri-lakshmi-stores', shops
shop = client.get('/api/public/shops/sri-lakshmi-stores').json()
assert shop['display_name'] == 'Sri Lakshmi Stores' and 'customers' not in shop, shop
assert client.get('/api/public/shops/nonexistent').status_code == 404

print('ALL E2E SMOKE CHECKS PASSED')
