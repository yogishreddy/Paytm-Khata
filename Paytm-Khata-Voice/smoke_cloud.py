"""End-to-end cloud smoke test against PUBLIC_BASE_URL."""
import os
import sys
import uuid
import httpx


def main():
    base = (sys.argv[1] if len(sys.argv) > 1 else os.getenv('PUBLIC_BASE_URL', 'http://127.0.0.1:8000')).strip().rstrip('/')
    passcode = os.getenv('DEMO_PASSCODE', '').strip()
    sid = f'smoke-{uuid.uuid4().hex[:8]}'
    name = f'CloudSmoke{uuid.uuid4().hex[:4]}'

    with httpx.Client(base_url=base, timeout=30.0) as client:
        r = client.get('/health')
        assert r.status_code == 200 and r.json().get('ok'), f'/health failed: {r.text}'
        print('PASS /health')

        r = client.get('/ready')
        assert r.status_code == 200 and r.json().get('db'), f'/ready failed: {r.text}'
        print('PASS /ready')

        st = client.get('/auth/status').json()
        if st.get('required'):
            assert passcode, 'DEMO_PASSCODE env var is required when passcode is enabled on server'
            lr = client.post('/auth/login', json={'passcode': passcode})
            assert lr.status_code == 200, f'/auth/login failed: {lr.text}'
            print('PASS /auth/login')

        r = client.post(f'/owner/{sid}', json={'action': 'ask', 'q': f'Add new customer {name}, phone 9876543299', 'lang': 'en'})
        if r.status_code == 200 and r.json().get('duplicate_customer'):
            r = client.post(f'/owner/{sid}', json={'action': 'ask', 'q': 'add new', 'lang': 'en'})
        assert r.status_code == 200 and r.json().get('kind') == 'customer', f'propose_customer failed: {r.text}'
        pid = r.json()['pending_id']
        r = client.post(f'/owner/{sid}', json={'action': 'save', 'pending_id': pid, 'phone': '9876543299', 'agree': True, 'lang': 'en'})
        assert r.status_code == 200 and r.json().get('created'), f'confirm_customer failed: {r.text}'
        cid = r.json()['customer_id']
        print(f'PASS create customer ({name}, id={cid})')

        r = client.post(f'/owner/{sid}', json={'action': 'ask', 'q': f'{name} took 250 on credit', 'lang': 'en'})
        assert r.status_code == 200 and r.json().get('amount') == '₹250', f'propose_entry failed: {r.text}'
        r = client.post(f'/owner/{sid}', json={'action': 'ask', 'q': 'yes', 'lang': 'en'})
        assert r.status_code == 200 and r.json().get('sent'), f'confirm_entry failed: {r.text}'
        eid = r.json()['entry_id']
        print(f'PASS add credit (entry_id={eid})')

        state = client.get(f'/state/{sid}?cid={cid}&lang=en').json()
        msg = next((m for m in state.get('messages', []) if m['entry_id'] == eid), None)
        assert msg and msg.get('token'), f'confirmation link missing for entry {eid}'
        token = msg['token']
        print('PASS fetch customer link')

        cr = client.post(f'/link/{token}', json={'action': 'CONFIRMED', 'note': 'Cloud smoke test'})
        assert cr.status_code == 200 and cr.json().get('ok'), f'customer confirm failed: {cr.text}'
        print('PASS confirm as customer')

        state2 = client.get(f'/state/{sid}?cid={cid}&lang=en').json()
        row = next((x for x in state2.get('rows', []) if x['id'] == eid), None)
        assert row and row['status'] == 'CONFIRMED', f'expected CONFIRMED, got {row}'
        audit_events = {a['event'] for a in state2.get('audit', []) if a.get('customer_id') == cid}
        assert 'CUSTOMER_CREATED' in audit_events and 'CONFIRMED' in audit_events, f'missing audit events: {audit_events}'
        print('PASS owner status CONFIRMED & audit verified')
        print('ALL CLOUD SMOKE CHECKS PASSED')


if __name__ == '__main__':
    main()
