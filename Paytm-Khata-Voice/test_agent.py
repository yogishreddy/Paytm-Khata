"""Khata Agent tests with a scripted model: loop, guardrails, inbox, approval, fallback."""
import asyncio, json, os, unittest

os.environ['DB'] = ':memory:'
os.environ.pop('DATABASE_URL', None)

import httpx

import copilot
from ledger import connect, Ledger
from seed import seed


def scripted(turns):
    """Fake Gemini: each turn is a list of (tool, args) calls."""
    seen = []

    def handler(req: httpx.Request):
        body = json.loads(req.content)
        seen.append(body)
        calls = turns.pop(0) if turns else [('finish', {'briefing': 'Done.'})]
        parts = [{'functionCall': {'name': n, 'args': a}} for n, a in calls]
        return httpx.Response(200, json={'candidates': [{'content': {'role': 'model', 'parts': parts}}]})
    return httpx.AsyncClient(transport=httpx.MockTransport(handler)), seen


class AgentTest(unittest.TestCase):
    def setUp(self):
        self.db = connect(':memory:')
        seed(self.db)
        self.l = Ledger(self.db)
        copilot.KEY = 'test-key'
        copilot._BUSY_UNTIL.clear()

    def run_review(self, turns, lang='en'):
        http, seen = scripted(turns)
        agent = copilot.KhataAgent(self.l, lang, http=http)
        r = asyncio.run(agent.review())
        return agent, r, seen

    def test_multi_step_parallel_tools_and_self_correction(self):
        agent, r, seen = self.run_review([
            [('shop_overview', {}), ('reminder_rules', {})],
            [('customer_profile', {'customer_id': 4})],
            # wrong amount -> refused
            [('propose_reminder', {'customer_id': 4, 'message': 'Namaste Suresh, please pay ₹2,000.', 'tone': 'firm', 'reason': '77 days'})],
            # fixed
            [('propose_reminder', {'customer_id': 4, 'message': 'Namaste Suresh, your balance at Sri Lakshmi Stores is ₹2,475. Please pay soon.', 'tone': 'firm', 'reason': '77 days old'})],
            [('finish', {'briefing': 'One reminder ready.'})],
        ])
        self.assertTrue(r['run']['mode'].startswith('ai'))
        self.assertEqual(r['run']['briefing'], 'One reminder ready.')
        tools = [s['tool'] for s in r['run']['trace']]
        self.assertEqual(tools[:2], ['shop_overview', 'reminder_rules'])          # parallel calls in one step
        self.assertIn('refused', r['run']['trace'][3]['result'])                   # guardrail fired
        self.assertEqual([a['kind'] for a in r['actions']], ['reminder'])          # only the fixed one queued
        # the refusal was sent back to the model so it could fix it
        self.assertIn('exact due amount', json.dumps(seen[3]['contents'][-1], ensure_ascii=False))

    def test_guardrails(self):
        a = copilot.KhataAgent(self.l, 'en')
        ok = 'Namaste Suresh, your balance at Sri Lakshmi Stores is ₹2,475. Please pay soon.'
        self.assertIn('first name', a.t_propose_reminder(4, ok.replace('Suresh', 'Sir'), 'firm', 'x')['refused'])
        self.assertIn('other amounts', a.t_propose_reminder(4, ok + ' Also ₹500 extra.', 'firm', 'x')['refused'])
        self.assertIn('polite', a.t_propose_reminder(4, ok + ' Or we call the police.', 'firm', 'x')['refused'])
        self.assertIn('dispute', a.t_propose_reminder(6, 'Namaste Ravi, ₹500 due.', 'firm', 'x')['refused'])          # open dispute
        self.assertIn('not_due', a.t_propose_reminder(3, 'Namaste Priya, ₹350 due.', 'gentle', 'x')['refused'])       # pays on time
        self.assertIn('numbers', a.t_propose_credit_limit(4, 0, 'seems risky')['refused'])
        self.assertIn('no open dispute', a.t_propose_dispute_followup(4, 'x')['refused'])
        self.assertTrue(a.t_propose_reminder(4, ok, 'firm', '77 days')['ok'])
        self.assertIn('Already', a.t_propose_reminder(4, ok, 'firm', '77 days')['refused'])
        # names written in Hindi or Telugu script are accepted
        self.assertTrue(a.t_propose_reminder(9, 'नमस्ते अर्जुन, आपका बकाया ₹2,525 है।', 'firm', '57 days').get('ok'))

    def test_model_cannot_write_to_ledger(self):
        before = self.db.execute('SELECT count(*) FROM transactions').fetchone()[0]
        _, r, _ = self.run_review([[('propose_entry', {'customer_id': 4, 'type': 'payment', 'amount': 2475})],
                                   [('void_entry', {'entry_id': 1})], [('finish', {'briefing': 'x'})]])
        self.assertEqual(self.db.execute('SELECT count(*) FROM transactions').fetchone()[0], before)
        self.assertIn('not available', r['run']['trace'][0]['result'])

    def test_owner_approves_then_rules_apply_again(self):
        _, r, _ = self.run_review([
            [('propose_reminder', {'customer_id': 4, 'message': 'Namaste Suresh, ₹2,475 is due at Sri Lakshmi Stores.', 'tone': 'firm', 'reason': '77 days'}),
             ('propose_credit_limit', {'customer_id': 9, 'limit_rupees': 0, 'reason': '57 days unpaid, 41% repaid'})],
            [('finish', {'briefing': 'ok'})]])
        rem = next(a for a in r['actions'] if a['kind'] == 'reminder')
        lim = next(a for a in r['actions'] if a['kind'] == 'credit_limit')
        out = copilot.decide(self.l, rem['id'], True)
        self.assertEqual(out['message'], rem['message'])
        self.assertEqual(self.l.collections_report()['reminded'], 1)
        with self.assertRaises(ValueError):
            copilot.decide(self.l, rem['id'], True)                                # handled once
        copilot.decide(self.l, lim['id'], True)
        prof = copilot.KhataAgent(self.l).t_customer_profile(9)
        self.assertEqual(prof['credit_limit']['limit'], '₹0')
        self.assertEqual(copilot.inbox(self.l)['actions'], [])

    def test_new_review_replaces_old_suggestions(self):
        self.run_review([[('propose_credit_limit', {'customer_id': 9, 'limit_rupees': 0, 'reason': '57 days'})], [('finish', {'briefing': 'a'})]])
        _, r, _ = self.run_review([[('finish', {'briefing': 'b'})]])
        self.assertEqual((r['run']['briefing'], r['actions']), ('b', []))

    def test_notes_are_remembered_for_next_run(self):
        self.run_review([[('remember', {'customer_id': 8, 'note': 'Pays after the 1st of the month'})], [('finish', {'briefing': 'x'})]])
        self.assertIn('Pays after the 1st of the month', copilot.KhataAgent(self.l).t_customer_profile(8)['your_notes'])

    def test_falls_back_to_basic_when_ai_is_down(self):
        def down(req):
            return httpx.Response(503, json={'error': 'busy'})
        agent = copilot.KhataAgent(self.l, 'hi', http=httpx.AsyncClient(transport=httpx.MockTransport(down)))
        r = asyncio.run(agent.review())
        self.assertEqual(r['run']['mode'], 'basic')
        self.assertIn('याद', r['run']['briefing'])
        self.assertTrue(any(a['kind'] == 'reminder' for a in r['actions']))
        self.assertTrue(any(a['kind'] == 'credit_limit' for a in r['actions']))
        # busy models are skipped next time
        self.assertTrue(all(m in copilot._BUSY_UNTIL for m in copilot.MODELS))

    def test_ask_uses_read_only_tools(self):
        http, _ = scripted([[('list_customers', {})], [('propose_credit_limit', {'customer_id': 4, 'limit_rupees': 0, 'reason': '77 days'})],
                            [('finish', {'briefing': 'Suresh owes ₹2,475.'})]])
        r = asyncio.run(copilot.KhataAgent(self.l, 'en', http=http).ask('Who owes most?'))
        self.assertEqual(r['answer'], 'Suresh owes ₹2,475.')
        self.assertIn('not available', r['trace'][1]['result'])


if __name__ == '__main__':
    unittest.main()
