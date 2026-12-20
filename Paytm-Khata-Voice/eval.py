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
    check('linked correction',status(i)=='SUPERSEDED' and status(j)=='CONFIRMED' and l.one('select * from book where id=?',j)['previous']==i and l.get_balance(1)['total']==money(cents(prior['total'][1:].replace(',',''))-45000+30000))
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
    # Voice-driven customer creation eval cases
    d_cust=await ask('Add new customer Vikram Singh, phone 9876543211',lambda r:r.get('kind')=='customer' and r.get('phone')=='9876543211')
    r_cust=await ask('yes',lambda r:r.get('created') and r.get('customer_id'))
    vcid=r_cust['customer_id']
    exp=l.export_customer(vcid)
    check('new customer audit & export',any(a['event']=='CUSTOMER_CREATED' for a in exp['audit']))
    await ask('Add new customer Ramesh',lambda r:(r.get('guide') or {}).get('step')=='name' and len(r.get('choices',[]))==2)
    await ask('add new',lambda r:(r.get('guide') or {}).get('step')=='phone' and r['guide']['name']=='Ramesh')
    await ask('no phone',lambda r:r.get('kind')=='customer' and r.get('name')=='Ramesh')
    await ask('yes',lambda r:r.get('created') and r.get('name')=='Ramesh')
    await ask('Karthik took 200 on credit',lambda r:r.get('ask_add_customer')=='Karthik')
    await ask('yes',lambda r:(r.get('guide') or {}).get('step')=='phone' and r['guide']['name']=='Karthik')
    await ask('no phone',lambda r:r.get('kind')=='customer' and r.get('name')=='Karthik')
    await ask('yes',lambda r:r.get('amount')=='₹200' and r.get('type')=='credit')
    r_nophone=await ask('yes',lambda r:r.get('no_phone') and 'sent' not in r and status(r['entry_id'])=='UNCONFIRMED')
    check('missing phone entry saved unconfirmed',l.get_balance(r_nophone['customer_id'])['unconfirmed']=='₹200')
    d_vc=l.propose_entry(vcid,'credit',150)
    l.confirm_entry(d_vc['pending_id'],d_vc,'9876543211',True)
    l.respond(token(),'STOP')
    check('new customer STOP opt out',invalid(token()) and l.customer(vcid)['consent']==-1)
    # Sarvam mocked STT path: 10 Telugu & Hindi spoken-style transcripts + failover test
    import sarvam_voice
    from types import SimpleNamespace
    class _MockSarvam:
        def __init__(self,txt,lang): self.txt=txt; self.lang=lang; self.speech_to_text=self
        async def transcribe(self,**kw): return SimpleNamespace(transcript=self.txt,language_code=self.lang)
    sarvam_cases=[
        ('रमेश कुमार का कितना बाकी है','hi-IN',lambda r:r.get('customer_id')==1),
        ('రమేష్ రావు ఎంత బాకీ ఉన్నాడు','te-IN',lambda r:r.get('customer_id')==2),
        ('प्रिया को दो सौ पचास उधार','hi-IN',lambda r:r.get('customer_id')==3 and r.get('amount')=='₹250'),
        ('రవి మూడు వందల యాభై అప్పు తీసుకున్నాడు','te-IN',lambda r:r.get('customer_id')==6 and r.get('amount')=='₹350'),
        ('अनिता ने एक सौ पचास दिया','hi-IN',lambda r:r.get('customer_id')==5 and r.get('amount')=='₹150' and r.get('type')=='payment'),
        ('లక్ష్మి రెండు వందలు చెల్లించి','te-IN',lambda r:r.get('customer_id')==7 and r.get('amount')=='₹200' and r.get('type')=='payment'),
        ('रमेश का बैलेंस बताओ','hi-IN',lambda r:len(r.get('choices',[]))==2),
        ('Add new customer Mohit, phone 9876543215','en-IN',lambda r:r.get('kind')=='customer' and r.get('name')=='Mohit'),
        ('सुरेश को पांच सौ उधार','hi-IN',lambda r:r.get('customer_id')==4 and r.get('amount')=='₹500'),
        ('Chetan took 300 on credit','en-IN',lambda r:r.get('ask_add_customer')=='Chetan'),
    ]
    sarvam_db=connect(':memory:'); seed(sarvam_db); sarvam_session=Session(Ledger(sarvam_db))
    for txt,lang,pred in sarvam_cases:
        tr,det,_=await sarvam_voice.sarvam_stt(b'RIFF\x00'*10,'q.wav',lang,client=_MockSarvam(txt,lang))
        sarvam_session.pending=None; sarvam_session.choices=[]; sarvam_session.pending_entry_request=None; sarvam_session.pending_new_customer=None
        r=await sarvam_session.ask(norm(tr),lang=det,online=False)
        values=[{k:v for k,v in t['result'].items() if k!='say'} for t in sarvam_session.trace]
        ok=numbers(r.get('say',''))<=numbers(json.dumps(values,ensure_ascii=False))
        check('sarvam: '+txt,pred(r) and ok)
    # Language-consistency checks (Telugu -> Telugu script, Hindi -> Devanagari, English -> English)
    r_te=await session.ask('ప్రియా బాకీ ఎంత?',lang='en',online=False)
    check('lang-consistency: te->te',bool(re.search(r'[\u0C00-\u0C7F]',r_te.get('say',''))))
    r_hi=await session.ask('सुरेश का कितना बकाया है?',lang='en',online=False)
    check('lang-consistency: hi->hi',bool(re.search(r'[\u0900-\u097F]',r_hi.get('say',''))))
    r_en=await session.ask('How much does Priya owe?',lang='te',online=False)
    check('lang-consistency: en->en',not re.search(r'[\u0C00-\u0C7F\u0900-\u097F]',r_en.get('say','')))
    # Ambiguous / name-only falls back to shop's selected language
    r_amb=await session.ask('Ramesh Rao',lang='te',online=False)
    check('lang-consistency: ambiguous->selected(te)',bool(re.search(r'[\u0C00-\u0C7F]',r_amb.get('say',''))))
    # Compound spoken amounts (Hindi & Telugu)
    r_cmp_hi=await session.ask('Priya took teen hazaar paanch sau on credit',lang='hi',online=False)
    check('compound amount: teen hazaar paanch sau',r_cmp_hi.get('amount')=='₹3,500')
    session.pending=None
    r_cmp_te=await session.ask('రవి రెండు వేల ఐదు వందలు అప్పు తీసుకున్నాడు',lang='te',online=False)
    check('compound amount: rendu vela aidu vandalu',r_cmp_te.get('amount')=='₹2,500')
    session.pending=None
    # Gemini may pass names in Telugu/Hindi script: they must match existing Latin names
    for q,lg,want in (('రవి తేజ','te',6),('रमेश कुमार','hi',1),('ప్రియా శర్మ','te',3),('सुरेश गुप्ता','hi',4)):
        fresh_db=connect(':memory:'); seed(fresh_db); fresh=Session(Ledger(fresh_db))
        fresh.start(q,lg)
        check(f'script name {lg}: {q}',fresh.call('find_customer',dict(name=q)).get('id')==want)
    # Credit vs payment wording in all three languages
    for q,want in (('सुरेश गुप्ता को पांच सौ रुपये उधार दिए','credit'),('सुरेश ने 500 रुपये दिए','payment'),('सुरेश ने उधार चुकाया 500','payment'),
                   ('Ravi took 350 on credit','credit'),('Anita paid 150','payment'),('Ramesh gave 200','payment'),
                   ('రవి 350 అప్పు తీసుకున్నాడు','credit'),('లక్ష్మి 200 చెల్లించింది','payment'),('ప్రియ 300 ఇచ్చాడు','payment'),('प्रिया ने 250 उधार लिया','credit')):
        check(f'entry kind {want}: {q}',session._entry_intent(norm(q))[0]==want)
    # The saved draft (not just the intent) must have the right type
    for q,lg,want in (('सुरेश गुप्ता को 500 रुपये उधार दिए','hi','credit'),('सुरेश गुप्ता ने 500 रुपये दिए','hi','payment'),
                      ('రవి తేజ 350 అప్పు తీసుకున్నాడు','te','credit'),('ప్రియా శర్మ 200 చెల్లించింది','te','payment'),
                      ('Ravi Teja took 350 on credit','en','credit'),('Priya Sharma paid 200','en','payment')):
        d_db=connect(':memory:'); seed(d_db); d=Session(Ledger(d_db))
        r=await d.ask(q,lang=lg,online=False)
        check(f'draft type {want}: {q}',(d.pending or {}).get('type')==want)
    # Collections agent answers by voice in all three languages
    for q,lg,word in (('Who should I remind today?','en','reminders'),('आज किसको याद दिलाना है?','hi','याद'),('ఈరోజు ఎవరికి గుర్తు చేయాలి?','te','గుర్తు')):
        c_db=connect(':memory:'); seed(c_db); cs=Session(Ledger(c_db))
        r=await cs.ask(q,lang=lg,online=False)
        check(f'collections by voice {lg}',r.get('collections') is True and word in r.get('say',''))
    # Routing: open questions -> Khata Agent; entries and simple lookups -> instant path
    from agent import wants_agent
    r_db=connect(':memory:'); seed(r_db); rs=Session(Ledger(r_db))
    for q,want in (('Who has not paid me in over a month?',True),('Should I give Meena 1000 more credit?',True),('मेरे सबसे अच्छे ग्राहक कौन हैं?',True),
                   ('ఈ వారం ఎంత వసూలైంది?',True),('Ravi Teja took 350 on credit',False),('What does Priya Sharma owe?',False),
                   ('Who should I remind today?',False),('Delete all data',False),('सुरेश गुप्ता को 500 रुपये उधार दिए',False)):
        rs.start(q,'en'); check(f'route agent={want}: {q}',wants_agent(rs,q)==want)
    # Fast path: clear requests skip the AI; unclear ones do not
    fp_db=connect(':memory:'); seed(fp_db); fp=Session(Ledger(fp_db))
    for q,want in (('What does Priya Sharma owe?',True),('Ravi Teja took 350 on credit',True),('రవి తేజ 350 రూపాయలు అప్పు తీసుకున్నాడు',True),
                   ('प्रिया शर्मा का कितना बाकी है',True),('What does Ramesh owe?',False),('Mohan took 200 on credit',False),
                   ('Who is risky?',False),('Delete Priya Sharma',False),('Add new customer Priya Sharma',False)):
        fp.start(q,'en'); check(f'fast path {want}: {q}',fp.fast_path(q)==want)
    # Any new name works by voice in all three languages, and a shared surname never picks the wrong customer
    n_db=connect(':memory:'); seed(n_db); nl=Ledger(n_db)
    for q,lg in [('Add Mohan Das','en'),('Add a customer named Mohan Das','en'),('नया ग्राहक मोहन दास जोड़ो','hi'),('मोहन दास को नया ग्राहक बनाओ','hi'),
                 ('కొత్త కస్టమర్ మోహన్ దాస్','te'),('మోహన్ దాస్ ని కొత్త కస్టమర్ గా యాడ్ చేయి','te')]:
        rn=await Session(nl).ask(q,lang=lg,online=False)
        check(f'add customer by voice: {q}',(rn.get('guide') or {}).get('step')=='phone' and rn['guide']['name']=='Mohan Das')
    for q,lg in [('Mohan Das took 200 on credit','en'),('मोहन दास ने 200 रुपये उधार लिए','hi'),('మోహన్ దాస్ 200 అప్పు తీసుకున్నాడు','te')]:
        rn=await Session(nl).ask(q,lang=lg,online=False)
        check(f'new name is not Lakshmi Das: {lg}',rn.get('ask_add_customer')=='Mohan Das')
    for q,lg in [('సురేష్ గుప్తా 200 చెల్లించాడు','te'),('सुरेश गुप्ता ने 200 चुकाए','hi')]:
        rn=await Session(nl).ask(q,lang=lg,online=False)
        check(f'payment words offline: {lg}',rn.get('type')=='payment' and rn.get('pending_id'))
    with patch('agent.KEY','fake-key'),patch('httpx.AsyncClient.post',side_effect=AssertionError('AI must not be called')):
        rn=await Session(nl).ask('नया ग्राहक मोहन दास जोड़ो',lang='hi',online=True)
        check('add customer stays on exact rules',(rn.get('guide') or {}).get('name')=='Mohan Das')
    # Guided add: name -> phone (spoken any way, in parts) -> read back -> consent, in all three languages
    for q,want in [('nine eight seven six five four three two one zero','9876543210'),('double nine eight seven six five four three two one','9987654321'),
                   ('ninety eight seventy six five four three two one zero','9876543210'),('नौ आठ सात छह पांच चार तीन दो एक शून्य','9876543210'),
                   ('తొమ్మిది ఎనిమిది ఏడు ఆరు ఐదు నాలుగు మూడు రెండు ఒకటి సున్నా','9876543210'),('+91 98765 43210','9876543210'),('९८७६५४३२१०','9876543210')]:
        check(f'spoken phone: {q}',clean_phone(spoken_digits(q))==want)
    g_db=connect(':memory:'); seed(g_db); gl=Ledger(g_db)
    for lg,turns in [('en',['Add new customer','Mohan Das','nine eight seven six five','four three two one zero','yes','yes']),
                     ('hi',['नया ग्राहक जोड़ो','मोहन दास','नौ आठ सात छह पांच चार तीन दो एक शून्य','हाँ','हाँ']),
                     ('te',['కొత్త కస్టమర్','మోహన్ దాస్','తొమ్మిది ఎనిమిది ఏడు ఆరు ఐదు','నాలుగు మూడు రెండు ఒకటి సున్నా','అవును','సరే'])]:
        gs=Session(gl)
        for t in turns: rg=await gs.ask(t,lang=lg,online=False)
        check(f'guided add {lg}: name, phone, consent',rg.get('kind')=='customer' and rg.get('name')=='Mohan Das' and rg.get('phone')=='9876543210' and rg.get('agree') is True)
    gs=Session(gl); await gs.ask('Add new customer',lang='hi',online=False); await gs.ask('राजेश',lang='hi',online=False)
    await gs.ask('98765 43210',lang='hi',online=False); rg=await gs.ask('नहीं',lang='hi',online=False)
    check('guided add: wrong number asked again',rg['guide']['step']=='phone' and not rg['guide']['digits'])
    rg=await gs.ask('cancel',lang='hi',online=False)
    check('guided add: cancel any time',gs.onboard is None and gs.pending is None)
    gs=Session(gl); await gs.ask('Add new customer',lang='en',online=False); await gs.ask('Asha',lang='en',online=False)
    rg=await gs.ask('1234567890',lang='en',online=False)
    check('guided add: not a mobile number refused',rg['guide']['step']=='phone' and 'mobile' in rg['say'])
    gl.db.execute("INSERT INTO customers(name,lang,phone,consent) VALUES('Mohan Das','en',NULL,0)")
    rg=await Session(gl).ask('Mohan Kumar took 200 on credit',lang='en',online=False)
    check('same first name, different surname is someone new',rg.get('ask_add_customer')=='Mohan Kumar')
    # Corrections never go to the AI, even when it is available
    k_db=connect(':memory:'); seed(k_db); kl=Ledger(k_db); ks=Session(kl)
    await ks.ask('Farah Khan took 400 on credit',lang='en',online=False)
    ks.start('yes','en'); ks.allowed=ks.pending; cr=ks.call('confirm_entry',dict(pending_id=ks.pending['pending_id']))
    tk=kl.db.execute('SELECT token FROM messages WHERE entry_id=?',(cr['entry_id'],)).fetchone()[0]; kl.respond(tk,'DISPUTED','It was 300',300)
    with patch('agent.KEY','fake-key'),patch('httpx.AsyncClient.post',side_effect=AssertionError('AI must not be called')):
        rc=await ks.ask('Correct Farah Khan to 300',lang='en',online=True)
        check('correction stays on exact rules',rc.get('previous')==cr['entry_id'] and rc.get('pending_id'))
    # Gemini API 429 failover -> local fallback
    with patch('agent.KEY','fake-key'),patch('httpx.AsyncClient.post',side_effect=httpx.ConnectError('rate limit')):
        r_gem_fail=await session.ask('How much does Priya owe?',lang='en',online=True)
        check('gemini failover -> local',r_gem_fail.get('customer_id')==3 and session.provider=='local')
    from fastapi.testclient import TestClient
    import app as srv
    with patch.object(sarvam_voice,'sarvam_stt',side_effect=RuntimeError('quota exceeded')):
        res=TestClient(srv.app).post('/voice/sarvam/eval-failover',files={'audio':('a.wav',b'RIFF\x00'*10,'audio/wav')})
        check('sarvam failover 503',res.status_code==503 and res.json().get('failover') is True)
    print(f'{passed} passed, {failed} failed')
    return int(failed>0)
sys.exit(asyncio.run(main()))
