import unittest
from seed import *
class Test(unittest.TestCase):
    def setUp(self):
        self.db=connect(':memory:')
        self.addCleanup(self.db.close)
        seed(self.db)
        self.l=Ledger(self.db)
    def save(self,d):
        r=self.l.confirm_entry(d['pending_id'],d)
        return r['entry_id'],self.db.execute('select token from messages order by rowid desc').fetchone()[0]
    def test_versions(self):
        l=self.l
        i,t=self.save(l.propose_entry(1,'credit',350))
        l.respond(t,'DISPUTED',amount=300)
        with self.assertRaises(ValueError): l.respond(t,'CONFIRMED')
        j,u=self.save(l.resolve_dispute(i,'correct_amount',300))
        l.respond(u,'CONFIRMED')
        self.assertEqual(l.one('select previous from book where id=?',j)['previous'],i)
        self.assertEqual(l.get_confirmation_status(i)['statuses'][0]['status'],'SUPERSEDED')
        with self.assertRaises(sqlite3.IntegrityError): self.db.execute('delete from audit')
    def test_stop(self):
        i,t=self.save(self.l.propose_entry(2,'payment',100))
        self.l.respond(t,'STOP')
        self.assertEqual(self.l.customer(2)['consent'],-1)
        with self.assertRaises(ValueError): self.l.link(t)
    def test_timeout(self):
        i,t=self.save(self.l.propose_entry(1,'credit',100))
        from unittest.mock import patch
        with patch.dict(os.environ,TIMEOUT_SECONDS='0'): self.l.expire()
        with self.assertRaises(ValueError): self.l.link(t)
        self.assertEqual(self.l.get_confirmation_status(i)['statuses'][0]['status'],'UNCONFIRMED')
    def test_export_and_why_rows(self):
        bal=self.l.get_balance(1)
        self.assertTrue(len(bal['rows'])>0)
        data=self.l.export_customer(1)
        self.assertEqual(data['customer']['id'],1)
        self.assertTrue(any(a['event']=='EXPORT' for a in data['audit']))

if __name__ == '__main__':
    unittest.main()
