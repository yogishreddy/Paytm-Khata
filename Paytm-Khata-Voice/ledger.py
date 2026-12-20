import sqlite3, os, secrets, time, re, json, statistics
from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher

IST = timezone(timedelta(hours=5, minutes=30))
DAY = 86400
PENDING = 'PENDING_CONFIRMATION'
def date(t=None):
    return datetime.fromtimestamp(t if t is not None else time.time(), IST).date().isoformat()

def cents(value):
    try:
        n = Decimal(str(value))*100
        if n.is_finite() and 0 < n < 10**12 and n == int(n):
            return int(n)
    except (InvalidOperation, OverflowError):
        pass
    raise ValueError('Enter a positive rupee amount with at most two decimal places.')

def money(n):
    return '₹'+format(Decimal(n)/100, ',.2f').removesuffix('.00')

def connect(path=None):
    target = (path or os.getenv('DATABASE_URL', '').strip() or os.getenv('DB', 'khata.db')).strip().strip('"').strip("'")
    if target.startswith(('postgres://', 'postgresql://')):
        from db_compat import PgDB, init_postgres_schema
        pg = PgDB(target)
        init_postgres_schema(pg)
        return pg
    db = sqlite3.connect(target, timeout=5, check_same_thread=False)
    db.row_factory = sqlite3.Row
    if target != ':memory:':
        db.execute('PRAGMA journal_mode=WAL')
    db.execute('PRAGMA busy_timeout=5000')
    db.executescript("""
    CREATE TABLE IF NOT EXISTS shop(name, cash DEFAULT 1);
    CREATE TABLE IF NOT EXISTS shop_profiles(slug PRIMARY KEY, display_name, description, address, public_phone, published DEFAULT 1);
    CREATE TABLE IF NOT EXISTS customers(id INTEGER PRIMARY KEY,name,lang,phone,consent DEFAULT 0,consent_at);
    CREATE TABLE IF NOT EXISTS transactions(id INTEGER PRIMARY KEY,customer_id,type,amount,created_at,previous,version);
    CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,ts,actor,event,customer_id,entry_id,detail);
    CREATE INDEX IF NOT EXISTS history ON audit(entry_id,id);
    CREATE TABLE IF NOT EXISTS messages(token PRIMARY KEY,entry_id,customer_id,sent,body);
    CREATE TABLE IF NOT EXISTS sessions(sid TEXT PRIMARY KEY, state_json TEXT, updated_at REAL);
    CREATE VIEW IF NOT EXISTS book AS SELECT t.*,a.event status,a.detail FROM transactions t
      JOIN audit a ON a.id=(SELECT max(id) FROM audit WHERE entry_id=t.id AND event NOT IN ('SENT','RATE_LIMIT','RESENT_REQUEST'));
    """)
    for table in ['transactions','audit','messages']:
        for op in ['UPDATE','DELETE']:
            db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_{op} BEFORE {op} ON {table} BEGIN SELECT RAISE(ABORT,'immutable'); END")
    return db

class MockChannel:
    def send(self, db, customer, entry, body):
        token = secrets.token_urlsafe(24)
        db.execute('INSERT INTO messages VALUES(?,?,?,?,?)',(token,entry['id'],customer['id'],time.time(),body))

class Ledger:
    def __init__(self, db, channel=None):
        self.db, self.channel = db, channel or MockChannel()
        self.shop,self.cash = db.execute('SELECT * FROM shop').fetchone()

    def one(self,sql,*args):
        row = self.db.execute(sql,args).fetchone()
        if not row: raise ValueError('Record unavailable or link already used.')
        return dict(row)

    def customer(self,cid):
        return self.one('SELECT * FROM customers WHERE id=?',cid)

    def event(self,actor,event,cid=None,eid=None,detail='',ts=None):
        self.db.execute('INSERT INTO audit VALUES(NULL,?,?,?,?,?,?)',(ts or time.time(),actor,event,cid,eid,detail))

    def log_blocked_action(self,reason):
        self.event('owner','BLOCKED',detail=str(reason)[:150])
        return dict(say='I can only manage shop records and send entry confirmations.',blocked=True)

    def find_customer(self,name):
        matches=[]
        for c in self.db.execute('SELECT id,name FROM customers ORDER BY name'):
            n=c['name'].lower()
            q=name.lower().strip()
            if q==n: return dict(c)
            if q and (n.startswith(q+' ') or max(SequenceMatcher(None,q,s).ratio() for s in [n,*n.split()])>=(.86 if ' ' in q else .76)):
                matches.append(dict(c))
        if len(matches)==1: return matches[0]
        return dict(choices=matches,say=' or '.join(c['name'] for c in matches)+'?' if matches else 'I couldn’t find that customer.')

    def entries(self,cid):
        return [dict(x) for x in self.db.execute("SELECT * FROM book WHERE customer_id=? AND status NOT IN ('VOID','SUPERSEDED') ORDER BY created_at,id",(cid,))]

    def get_balance(self,customer_id):
        c=self.customer(customer_id)
        entries=self.entries(customer_id)
        parts=dict(confirmed=0,unconfirmed=0,disputed=0)
        for x in entries:
            s=x['status']
            key='confirmed' if s in ('CONFIRMED','VERIFIED_BY_PAYMENT') else 'disputed' if s=='DISPUTED' else 'unconfirmed'
            parts[key]+=x['amount']*(1 if x['type']=='credit' else -1)
        total=money(sum(parts.values()))
        a,b,d=map(money,parts.values())
        rows=[dict(id=x['id'],type=x['type'],amount=money(x['amount']),status=x['status'],date=date(x['created_at']),version=x['version']) for x in entries[-10:][::-1]]
        return dict(customer_id=c['id'],name=c['name'],total=total,confirmed=a,unconfirmed=b,disputed=d,rows=rows,
            say=f"{c['name']}’s recorded balance is {total}. {a} confirmed, {b} unconfirmed and {d} disputed.")

    def export_customer(self,customer_id):
        c=self.customer(customer_id)
        self.event('owner','EXPORT',customer_id,detail='Customer record exported')
        entries=[dict(id=x['id'],type=x['type'],amount=money(x['amount']),status=x['status'],version=x['version'],previous=x['previous'],date=date(x['created_at']),detail=x['detail'])
                 for x in self.db.execute('SELECT * FROM book WHERE customer_id=? ORDER BY id',(customer_id,))]
        history=[dict(x) for x in self.db.execute('SELECT id,ts,actor,event,entry_id,detail FROM audit WHERE customer_id=? ORDER BY id',(customer_id,))]
        return dict(shop=self.shop,exported_at=date(),customer=dict(id=c['id'],name=c['name'],lang=c['lang'],phone=c['phone'],consent=c['consent'],consent_at=date(c['consent_at']) if c['consent_at'] else None),entries=entries,audit=history)

    def period_totals(self,start,end):
        rows=self.db.execute("SELECT * FROM book WHERE status NOT IN ('VOID','SUPERSEDED') AND date(created_at,'unixepoch','+330 minutes') BETWEEN ? AND ?",(start,end))
        sums={'credit':0,'payment':0}
        for x in rows: sums[x['type']]+=x['amount']
        a,b=map(money,sums.values())
        return dict(start=start,end=end,credit=a,payment=b,say=f'Recorded credit {a}, payments {b}, including unconfirmed and disputed records.')

    def score(self,cid):
        rows=self.entries(cid)
        now=time.time()
        queue=[]; paid=credit=confirmed=late=advance=0
        months=[0,0,0]; last=None
        for x in rows:
            if x['status']=='DISPUTED': continue
            amount=x['amount']; t=x['created_at']; days=int((now-t)/DAY)
            if x['type']=='credit':
                if days<90:
                    credit+=amount; months[max(0,days)//30]+=amount
                    if x['status']=='CONFIRMED': confirmed+=amount
                used=min(advance,amount); advance-=used
                if amount>used: queue.append([amount-used,t])
            else:
                last=days
                if days<90: paid+=amount
                while queue and amount:
                    use=min(queue[0][0],amount); queue[0][0]-=use; amount-=use
                    if not queue[0][0]:
                        late+=int(t-queue.pop(0)[1]>30*DAY)
                advance+=amount
        bal=sum(q[0] for q in queue)
        age=int((now-queue[0][1])/DAY) if queue else 0
        typical=statistics.median(months) or max(months)
        ratio=min(100,100*paid//credit) if credit else 100
        share=100*confirmed//credit if credit else None
        factors=[(min(15,bal//10000),f'{money(bal)} outstanding'),
            (min(25,age//2),f'Oldest unpaid credit is {age} days old'),
            (min(15,(last if last!=None else age)//3),f'Last payment {last} days ago' if last!=None else 'No payment recorded'),
            ((100-ratio)//5,f'{ratio}% repaid against recent credit' if credit else 'No recent credit'),
            (min(10,late*5),f'{late} credits settled after 30 days'),
            (10 if bal>typical else 0,f'Typical monthly credit is {money(typical)}'),
            ((100-share)//20 if share!=None else 0,f'{share}% of recent credit confirmed' if share!=None else 'No recent credit')]
        score=sum(p for p,_ in factors) if bal else 0
        return dict(customer_id=cid,name=self.customer(cid)['name'],score=score,label='Pause new credit' if score>=60 else 'Watch' if score>=30 else 'OK',
            reasons=[s for _,s in sorted(factors,key=lambda x:-x[0])[:2]] if rows else ['New customer','No repayment history'],
            disputes=sum(x['status']=='DISPUTED' for x in rows),share=share,room=money(max(0,typical-bal)),
            # Plain facts for the app to show in the owner's language.
            facts=dict(outstanding=money(bal),oldest_unpaid_days=age if bal else 0,last_payment_days=last,
                       late_count=late,repaid_pct=ratio if credit else None,has_history=bool(rows)))

    # ---- Collections agent --------------------------------------------------
    # Plans who to remind today, how firmly, and in which language. Rules are
    # enforced here in code (consent, STOP, disputes, spacing), never by the AI.
    REMIND_GAP_DAYS=3
    MIN_REMIND_PAISE=10000

    def _last_event_ts(self,cid,event):
        r=self.db.execute('SELECT max(ts) FROM audit WHERE customer_id=? AND event=?',(cid,event)).fetchone()
        return r[0] if r and r[0] else None

    def collections_plan(self,now=None):
        now=now or time.time()
        plan=[]; skipped=[]
        for c in self.db.execute('SELECT id,name,lang,phone,consent FROM customers').fetchall():
            cid=c['id']; r=self.score(cid); f=r['facts']
            due=int(Decimal(f['outstanding'][1:].replace(',',''))*100)
            if due<=0: continue
            rows=self.entries(cid)
            why=None
            if c['consent']==-1: why='stopped'
            elif c['consent']!=1 or not c['phone']: why='no_consent'
            elif any(x['status']=='DISPUTED' for x in rows): why='dispute'
            last=self._last_event_ts(cid,'REMINDER_SENT')
            if not why and last and now-last<self.REMIND_GAP_DAYS*DAY: why='recent'
            if not why and due<self.MIN_REMIND_PAISE: why='small'
            if not why and r['label']=='OK' and f['oldest_unpaid_days']<7: why='not_due'
            if why:
                skipped.append(dict(customer_id=cid,name=c['name'],due=money(due),why=why)); continue
            # Learn from what happened: reminders since their last payment.
            paid_at=max([x['created_at'] for x in rows if x['type']=='payment']+[0])
            ignored=self.db.execute("SELECT count(*) FROM audit WHERE customer_id=? AND event='REMINDER_SENT' AND ts>?",(cid,paid_at)).fetchone()[0]
            age=f['oldest_unpaid_days']
            tone='firm' if (r['label']=='Pause new credit' or age>45 or ignored>=2) else 'due' if (r['label']=='Watch' or age>20) else 'gentle'
            plan.append(dict(customer_id=cid,name=c['name'],phone=c['phone'],lang=c['lang'] or 'en',due=money(due),due_paise=due,
                             tone=tone,oldest_days=age,ignored=ignored,label=r['label'],priority=r['score']+min(age,90)+10*ignored))
        plan.sort(key=lambda x:-x['priority'])
        return dict(plan=plan,skipped=skipped,total=money(sum(x['due_paise'] for x in plan)))

    def record_reminder(self,cid,tone,now=None):
        now=now or time.time()
        c=self.customer(cid)
        if c['consent']!=1 or not c['phone']: raise ValueError('This customer has not agreed to messages.')
        last=self._last_event_ts(cid,'REMINDER_SENT')
        if last and now-last<self.REMIND_GAP_DAYS*DAY: raise ValueError('Already reminded in the last 3 days.')
        self.event('owner','REMINDER_SENT',cid,detail=json.dumps(dict(tone=tone)),ts=now)
        return dict(ok=True,customer_id=cid)

    def collections_report(self,days=7,now=None):
        # Outcome: money paid within 7 days after a reminder.
        now=now or time.time(); since=now-days*DAY
        reminded=self.db.execute("SELECT customer_id,min(ts) FROM audit WHERE event='REMINDER_SENT' AND ts>? GROUP BY customer_id",(since,)).fetchall()
        collected=0; payers=0
        for cid,ts in reminded:
            got=sum(x['amount'] for x in self.entries(cid) if x['type']=='payment' and x['status']!='DISPUTED' and ts<=x['created_at']<=ts+7*DAY)
            if got: payers+=1; collected+=got
        return dict(reminded=len(reminded),paid=payers,collected=money(collected),days=days)

    # Customer self sign-up by QR. The customer gives their own name, number and
    # consent; the owner approves before they become a customer.
    JOIN_TABLE="CREATE TABLE IF NOT EXISTS join_requests(id TEXT PRIMARY KEY, name TEXT, phone TEXT, lang TEXT, created_at DOUBLE PRECISION, status TEXT)"

    def join_request(self,name,phone,lang='en',agree=False):
        clean=' '.join(str(name or '').split())[:60]
        digits=re.sub(r'\D','',str(phone or ''))[-10:]
        if len(clean)<2: raise ValueError('Please enter your name.')
        if not re.fullmatch(r'[6-9]\d{9}',digits): raise ValueError('Enter a valid 10-digit mobile number.')
        if not agree: raise ValueError('Please agree to receive entry confirmations.')
        lang=lang if lang in ('en','hi','te') else 'en'
        for c in self.db.execute('SELECT id,phone FROM customers'):
            if re.sub(r'\D','',str(c['phone'] or ''))[-10:]==digits: return dict(already=True)
        if self.db.execute("SELECT 1 FROM join_requests WHERE phone=? AND status='PENDING'",(digits,)).fetchone(): return dict(pending=True)
        rid=secrets.token_urlsafe(9)
        self.db.execute("INSERT INTO join_requests VALUES(?,?,?,?,?,'PENDING')",(rid,clean,digits,lang,time.time()))
        self.event('customer','JOIN_REQUEST',detail=json.dumps(dict(name=clean,lang=lang)))
        return dict(ok=True,id=rid)

    def join_requests(self):
        return [dict(r) for r in self.db.execute("SELECT id,name,phone,lang,created_at FROM join_requests WHERE status='PENDING' ORDER BY created_at")]

    def decide_join(self,rid,approve):
        r=self.db.execute("SELECT * FROM join_requests WHERE id=? AND status='PENDING'",(rid,)).fetchone()
        if not r: raise ValueError('This request was already handled.')
        self.db.execute('UPDATE join_requests SET status=? WHERE id=?',('APPROVED' if approve else 'REJECTED',rid))
        if not approve:
            self.event('owner','JOIN_REJECTED',detail=r['name'])
            return dict(say=f"Request from {r['name']} declined.")
        now=time.time()
        cid=self.db.execute('INSERT INTO customers(name,lang,phone,consent,consent_at) VALUES(?,?,?,?,?)',(r['name'],r['lang'],r['phone'],1,r['created_at'])).lastrowid
        self.event('owner','CUSTOMER_CREATED',cid,detail=json.dumps(dict(name=r['name'],lang=r['lang'],phone=True,consent=1,via='qr')),ts=now)
        self.event('customer','CONSENT',cid,detail='Given by customer at QR sign-up',ts=r['created_at'])
        return dict(customer_id=cid,name=r['name'],created=True,say=f"Added {r['name']}.")

    def risk_rank(self,top_n=5):
        ranks=sorted([self.score(c[0]) for c in self.db.execute('SELECT id FROM customers')],key=lambda r:-r['score'])[:max(1,int(top_n))]
        return dict(ranks=ranks,say=f"The pattern suggests reviewing {ranks[0]['name']} first. You decide whether to extend credit." if ranks else 'No customers.')

    def credit_headroom(self,customer_id,extra_amount):
        r=self.score(customer_id)
        extra=cents(extra_amount)
        room=int(Decimal(r['room'][1:].replace(',',''))*100)
        return dict(**r,extra=money(extra),remaining=money(max(0,room-extra)),say=f"The pattern suggests {r['room']} of room against typical monthly credit. {money(extra)} is {'above' if extra>room else 'within'} that amount, and you decide.")

    def propose_customer(self,name,phone=None,language='en',force_new=False):
        clean=' '.join(str(name or '').split())
        if not clean: raise ValueError('Customer name is required.')
        lang=str(language or 'en')[:2].lower()
        if lang not in ('en','hi','te'): lang='en'
        phone_clean=str(phone or '').strip() or None
        if phone_clean and not re.fullmatch(r'(?:\+91)?[6-9]\d{9}',phone_clean):
            raise ValueError('Enter a valid 10-digit mobile number.')
        if not force_new:
            existing=self.find_customer(clean)
            matches=[existing] if 'id' in existing else existing.get('choices',[])
            if matches:
                names_str=', '.join(m['name'] for m in matches)
                return dict(duplicate_customer=clean,choices=matches,say=f"Similar customer found ({names_str}). Use existing or add {clean} as a new customer?")
        return dict(pending_id=secrets.token_hex(10),kind='customer',name=clean,phone=phone_clean,language=lang,need_consent=True,
            say=f"Add new customer {clean}"+(f", phone {phone_clean}" if phone_clean else ", no phone number")+". Confirm?")

    def confirm_customer(self,pending_id,draft,phone='',agree=False,language=None):
        if not draft or draft.get('kind')!='customer' or pending_id!=draft.get('pending_id'):
            raise ValueError('Read back a new customer proposal first.')
        phone_clean=str(phone or '').strip() or draft.get('phone')
        if phone_clean and not re.fullmatch(r'(?:\+91)?[6-9]\d{9}',phone_clean):
            raise ValueError('Enter a valid 10-digit mobile number.')
        lang=str(language or draft.get('language') or 'en')[:2].lower()
        if lang not in ('en','hi','te'): lang='en'
        consent=1 if (agree and phone_clean) else 0
        consent_at=time.time() if consent==1 else None
        cid=self.db.execute('INSERT INTO customers(name,lang,phone,consent,consent_at) VALUES(?,?,?,?,?)',(draft['name'],lang,phone_clean,consent,consent_at)).lastrowid
        self.event('owner','CUSTOMER_CREATED',cid,detail=json.dumps(dict(name=draft['name'],lang=lang,phone=bool(phone_clean),consent=consent)))
        if consent==1: self.event('owner','CONSENT',cid,ts=consent_at)
        return dict(customer_id=cid,name=draft['name'],phone=phone_clean,language=lang,consent=consent,created=True,
            say=f"Added {draft['name']}."+( "" if phone_clean else " No phone number."))

    def propose_entry(self,customer_id,type,amount):
        c=self.customer(customer_id)
        if type not in ('credit','payment','settle'): raise ValueError('Unknown entry type.')
        if type=='settle':
            b=self.get_balance(customer_id)
            if b['unconfirmed']!='₹0' or b['disputed']!='₹0' or any(x['status'] not in ('CONFIRMED','VERIFIED_BY_PAYMENT') for x in self.entries(customer_id)):
                raise ValueError('Review disputed or unconfirmed records before settling.')
            amount=b['total'][1:].replace(',','')
        return self.draft(c,type,cents(amount))

    def draft(self,c,kind,n,old=None):
        need=c['consent']==0 and (kind=='credit' or self.cash) and kind!='void'
        return dict(pending_id=secrets.token_hex(10),customer_id=c['id'],name=c['name'],type=kind,amount=money(n),previous=old,
            need_consent=bool(need),say=f"{c['name']}, {'corrected ' if old and kind!='void' else ''}{kind} {money(n)}. "+('Enter their phone and confirm permission before saving.' if need else 'Confirm this change?'))

    def resolve_dispute(self,entry_id,action,new_amount=None):
        x=self.one("SELECT * FROM book WHERE id=? AND status='DISPUTED'",entry_id)
        if action=='void': return self.void_entry(entry_id)
        if action!='correct_amount': raise ValueError('Choose correct amount or void.')
        return self.draft(self.customer(x['customer_id']),x['type'],cents(new_amount),entry_id)

    def void_entry(self,entry_id):
        x=self.one("SELECT * FROM book WHERE id=? AND status NOT IN ('VOID','SUPERSEDED')",entry_id)
        return self.draft(self.customer(x['customer_id']),'void',x['amount'],entry_id)

    def insert(self,cid,kind,n,ts,status,previous=None,version=1,actor='owner'):
        eid=self.db.execute('INSERT INTO transactions VALUES(NULL,?,?,?,?,?,?)',(cid,kind,n,ts,previous,version)).lastrowid
        self.event(actor,status,cid,eid,json.dumps(dict(type=kind,amount=money(n),version=version,previous=previous)),ts)
        return eid

    def confirm_entry(self,pending_id,draft,phone='',agree=False):
        if not draft or pending_id!=draft['pending_id']: raise ValueError('Read back a new proposal first.')
        cid=draft['customer_id']; c=self.customer(cid)
        old=draft['previous']; kind=draft['type']
        n=cents(draft['amount'][1:].replace(',',''))
        version=1
        if old:
            x=self.one("SELECT * FROM book WHERE id=? AND status NOT IN ('VOID','SUPERSEDED')",old)
            if kind=='void':
                self.event('owner','VOID',cid,old)
                return dict(say='Entry voided.',customer_id=cid)
            if x['status']!='DISPUTED': raise ValueError('Dispute already resolved.')
            version=x['version']+1
            self.event('owner','SUPERSEDED',cid,old)
        if kind=='settle':
            if self.propose_entry(cid,kind,0)['amount']!=draft['amount']: raise ValueError('Balance changed. Review again.')
            kind='payment'
        if draft['need_consent'] and c['consent']==0:
            if not phone and not agree and self.db.execute("SELECT 1 FROM audit WHERE customer_id=? AND event='CUSTOMER_CREATED'",(cid,)).fetchone():
                eid=self.insert(cid,kind,n,time.time(),'UNCONFIRMED',old,version)
                return dict(say='Saved as unconfirmed. No phone number.',entry_id=eid,customer_id=cid,no_phone=True)
            if not agree or not re.fullmatch(r'(?:\+91)?[6-9]\d{9}',phone): raise ValueError('Enter a valid mobile number and confirm permission.')
            self.db.execute('UPDATE customers SET consent=1,phone=?,consent_at=? WHERE id=?',(phone,time.time(),cid))
            self.event('owner','CONSENT',cid)
        send=kind=='credit' or self.cash or old
        status=PENDING if send and c['consent']!=-1 else 'UNCONFIRMED'
        eid=self.insert(cid,kind,n,time.time(),status,old,version)
        result=self.send_confirmation(eid) if status==PENDING else dict(say='Saved as unconfirmed. '+('Updates stopped.' if c['consent']==-1 else 'Cash confirmations are off.'))
        return dict(**result,entry_id=eid,customer_id=cid)

    def send_confirmation(self,entry_id):
        x=self.one("SELECT * FROM book WHERE id=? AND status IN ('PENDING_CONFIRMATION','UNCONFIRMED')",entry_id)
        cid=x['customer_id']; c=self.customer(cid)
        if c['consent']!=1 or x['type']=='payment' and not self.cash and not x['previous']:
            return dict(say='Messaging disabled.')
        if self.db.execute('SELECT count(*) FROM messages WHERE customer_id=? AND sent>?',(cid,time.time()-3600)).fetchone()[0]>=5:
            self.event('system','RATE_LIMIT',cid,entry_id)
            if not self.db.execute('SELECT 1 FROM messages WHERE entry_id=?',(entry_id,)).fetchone():
                self.event('system','UNCONFIRMED',cid,entry_id)
            return dict(say='Message limit reached. No new confirmation sent.')
        if x['status']!=PENDING: self.event('system',PENDING,cid,entry_id)
        words={'en':['Credit','Payment','Confirm or dispute'],'hi':['उधार','भुगतान','पुष्टि करें या आपत्ति करें'],'te':['అప్పు','చెల్లింపు','నిర్ధారించండి లేదా అభ్యంతరం చెప్పండి']}[c['lang']]
        body=f"{self.shop} · {words[int(x['type']=='payment')]} {money(x['amount'])} · {date(x['created_at'])} · {words[2]} · STOP"
        self.channel.send(self.db,c,x,body)
        self.event('system','SENT',cid,entry_id)
        return dict(say='Confirmation sent. Still unconfirmed.',sent=entry_id)

    def expire(self):
        for x in self.db.execute("SELECT * FROM book WHERE status=? AND (SELECT max(sent) FROM messages WHERE entry_id=book.id)<=?",(PENDING,time.time()-int(os.getenv('TIMEOUT_SECONDS','86400')))).fetchall():
            self.event('system','UNCONFIRMED',x['customer_id'],x['id'],'Timed out')

    def link(self,token):
        return self.one("""SELECT b.id,b.type,b.customer_id,b.amount,b.created_at,c.lang FROM book b JOIN customers c ON c.id=b.customer_id
        JOIN messages m ON b.id=m.entry_id WHERE m.token=? AND b.status=? AND c.consent=1
        AND m.sent=(SELECT max(m2.sent) FROM messages m2 WHERE m2.entry_id=b.id)""",token,PENDING)

    def respond(self,token,action,note='',amount=None):
        x=self.link(token); cid=x['customer_id']
        if action=='STOP':
            self.db.execute('UPDATE customers SET consent=-1 WHERE id=?',(cid,))
            self.event('customer','STOP',cid)
            for e in self.entries(cid):
                if e['status']==PENDING: self.event('system','UNCONFIRMED',cid,e['id'],'Stopped')
        elif action in ('CONFIRMED','DISPUTED'):
            detail=json.dumps(dict(note=note[:240],their_amount=money(cents(amount)) if amount and action=='DISPUTED' else None),ensure_ascii=False)
            self.event('customer',action,cid,x['id'],detail)
        else: raise ValueError('Invalid response.')

    def get_confirmation_status(self,entry_id=None,customer_id=None):
        rows=[self.one('SELECT * FROM book WHERE id=?',entry_id)] if entry_id else self.entries(customer_id)[::-1]
        return dict(statuses=[dict(entry_id=x['id'],amount=money(x['amount']),status=x['status'],detail=x['detail']) for x in rows],
            say='Latest status is '+rows[0]['status'].replace('_',' ').lower()+'.' if rows else 'No entries.')

