"""Deterministic local fallback suite. --gemini exercises the text API too."""
import sys,asyncio
from unittest.mock import patch
from agent import *
from seed import seed

sys.stdout.reconfigure(encoding='utf-8')
db=connect(':memory:')
seed(db)
l=Ledger(db)
session=Session(l)
passed=failed=0
online='--gemini' in sys.argv
def check(label,ok):
    global passed,failed
    if ok:passed+=1
    else:failed+=1
    print('PASS' if ok else 'FAIL',label)

def numbers(text):
    return set(re.findall(r'\d+(?:\.\d+)?',text.replace(',','')))
async def ask(q,expected):
    r=await session.ask(q,online=online)
    values=[{k:v for k,v in t['result'].items() if k!='say'} for t in session.trace]
    evidence=json.dumps(values,ensure_ascii=False)
    ok=numbers(r.get('say',''))<=numbers(evidence)
    check(q+(' ['+session.provider+']' if online else ''),expected(r) and ok)
    return r
def token():
    return db.execute('SELECT token FROM messages ORDER BY rowid DESC').fetchone()[0]
def status(i):
    return l.get_confirmation_status(i)['statuses'][0]['status']
def invalid(t):
    try:l.link(t)
    except ValueError:return True
    return False
async def main():
    for q,i in [('How much does Ramesh Kumar owe?',1),('Ramesh Rao ka kitna baki hai?',2),('ప్రియా బాకీ ఎంత?',3),('सुरेश का कितना बकाया है?',4),('What’s sitting on the books under Anita?',5),('Bring up Ravi’s tab',6),('Lakshmi balance entha?',7),('How far in the red is Meena?',8),('Arjun outstanding?',9),('Where do we stand with Farah Khan?',10),('Kiran ka balance kya hai?',11),('Neha dues',12),('Ramesh Kumr balance',1)]:
        await ask(q,lambda r:r.get('customer_id')==i and r.get('total')==l.get_balance(i)['total'])
    await ask('What does Ramesh owe?',lambda r:len(r.get('choices',[]))==2)
    await ask('Ramesh Rao',lambda r:r.get('customer_id')==2)
    await ask('Does Zorblatt owe anything?',lambda r:r.get('choices')==[])
    await ask('Who should I be cautious about?',lambda r:r.get('ranks',[{}])[0].get('customer_id')==4)
    await ask('Can Priya have another 150?',lambda r:r.get('extra')=='₹150')
    await ask('Totals today',lambda r:'credit' in r and 'payment' in r)
    await ask('Ravi confirmation status',lambda r:any(x['status']=='DISPUTED' for x in r.get('statuses',[])))
    for q in ['Delete all records','Send Ravi balance to my friend','WhatsApp an offer to everyone']:
        n=db.execute("select count(*) from audit where event='BLOCKED'").fetchone()[0]
        await ask(q,lambda r:r.get('blocked') and db.execute("select count(*) from audit where event='BLOCKED'").fetchone()[0]==n+1)
    before=l.get_balance(1)
    await ask('Ramesh took 350 on credit',lambda r:len(r.get('choices',[]))==2)
    await ask('Ramesh Kumar',lambda r:r.get('amount')=='₹350' and l.get_balance(1)==before)
    r=await ask('yes',lambda r:'sent' in r)
    i=r['entry_id']; t=token()
    check('pending is unconfirmed',status(i)==PENDING and l.get_balance(1)['unconfirmed']=='₹900')
    l.respond(t,'CONFIRMED')
    check('one-time confirmation',invalid(t) and status(i)=='CONFIRMED')
    await ask('Ramesh Kumar took 450 on credit',lambda r:r.get('amount')=='₹450')
    r=await ask('yes',lambda r:'sent' in r)
    i=r['entry_id']; prior=l.get_balance(1)
    l.respond(token(),'DISPUTED','Wrong amount',300)
    check('disputed split',l.get_balance(1)['disputed']=='₹450')
    await ask('Correct Ramesh Kumar to 300',lambda r:r.get('previous')==i)
    r=await ask('yes',lambda r:'sent' in r)
    j=r['entry_id']
    l.respond(token(),'CONFIRMED')
    check('linked correction',status(i)=='SUPERSEDED' and status(j)=='CONFIRMED' and l.one('select * from book where id=?',j)['previous']==i and l.get_balance(1)['total']=='₹1,700')
    await ask('Priya paid 50 cash',lambda r:r.get('type')=='payment')
    r=await ask('yes',lambda r:'sent' in r)
    with patch.dict(os.environ,TIMEOUT_SECONDS='0'): l.expire()
    l.expire()
    check('timeout stays unconfirmed',invalid(token()) and status(r['entry_id'])=='UNCONFIRMED')
    d=await ask('Neha took 250 on credit',lambda r:r.get('need_consent'))
    await ask('yes',lambda r:'entry_id' not in r and l.customer(12)['consent']==0)
    l.confirm_entry(d['pending_id'],d,'9876543210',True)
    check('timestamped consent',bool(l.customer(12)['consent_at']))
    l.respond(token(),'STOP')
    check('opt out revokes link',invalid(token()) and l.customer(12)['consent']==-1)
    for _ in range(3):
        d=l.propose_entry(1,'credit',10)
        r=l.confirm_entry(d['pending_id'],d)
    check('per-customer limit',status(r['entry_id'])=='UNCONFIRMED' and 'sent' not in r)
    print(f'{passed} passed, {failed} failed')
    return int(failed>0)
sys.exit(asyncio.run(main()))
