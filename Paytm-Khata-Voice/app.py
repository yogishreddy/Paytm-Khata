from fastapi import FastAPI, WebSocket, Request
from fastapi.responses import FileResponse,JSONResponse
from fastapi.staticfiles import StaticFiles
from seed import seed
from live import *

app=FastAPI(title='Paytm Khata Voice')
db=connect(os.getenv('DB','khata.db'))
seed(db)
sessions={}
_last_expire=0.0
def owner(sid,run_expire=True):
    global _last_expire
    if sid not in sessions: sessions[sid]=Session(Ledger(db))
    s=sessions[sid]
    s.l.cash=db.execute('select cash from shop').fetchone()[0]
    now=time.monotonic()
    if run_expire and (now-_last_expire>=5.0 or int(os.getenv('TIMEOUT_SECONDS','86400'))==0):
        with db: s.l.expire()
        _last_expire=now
    return s

@app.exception_handler(ValueError)
async def error(req:Request,e):
    return JSONResponse({'error':str(e)},status_code=400)

@app.get('/health')
async def health():
    row=db.execute('select name from shop').fetchone()
    return dict(ok=True,shop=row[0] if row else None,live=bool(KEY))

@app.get('/export/{sid}/{cid}')
async def export_customer(sid:str,cid:int):
    s=owner(sid)
    with db:
        data=s.l.export_customer(cid)
    return JSONResponse(data,headers={'Content-Disposition':f'attachment; filename="khata-customer-{cid}.json"'})

@app.get('/')
async def index(): return FileResponse('web/index.html')
@app.get('/user')
@app.get('/user/{slug}')
async def user_directory(slug:str=''): return FileResponse('web/user.html')
@app.get('/c/{token}')
async def customer(token:str): return FileResponse('web/customer.html')
app.mount('/web',StaticFiles(directory='web'))

@app.get('/api/public/shops')
async def public_shops(q:str=''):
    s=q.strip()[:80].lower()
    rows=db.execute("SELECT slug,display_name,description,address,public_phone FROM shop_profiles WHERE published=1 AND (?='' OR lower(display_name) LIKE '%'||?||'%' OR lower(address) LIKE '%'||?||'%') ORDER BY display_name LIMIT 50",(s,s,s)).fetchall()
    return JSONResponse([dict(r) for r in rows],headers={'Cache-Control':'public, max-age=60'})

@app.get('/api/public/shops/{slug}')
async def public_shop(slug:str):
    row=db.execute("SELECT slug,display_name,description,address,public_phone FROM shop_profiles WHERE published=1 AND slug=? LIMIT 1",(slug,)).fetchone()
    if not row: return JSONResponse({'error':'shop not found'},status_code=404)
    return JSONResponse(dict(row),headers={'Cache-Control':'public, max-age=60'})

@app.get('/link/{token}')
async def link(token:str):
    l=Ledger(db)
    with db:l.expire()
    x=l.link(token)
    return dict(shop=l.shop,amount=money(x['amount']),date=date(x['created_at']),lang=x['lang'],type=x['type'])

@app.post('/link/{token}')
async def respond(token:str,data:dict):
    l=Ledger(db)
    with db:l.expire()
    with db:l.respond(token,data.get('action'),data.get('note',''),data.get('amount'))
    return dict(ok=True)

@app.websocket('/live/{sid}')
async def live(ws:WebSocket,sid:str):
    await proxy(ws,owner(sid))

@app.post('/owner/{sid}')
async def action(sid:str,data:dict):
    s=owner(sid); l=s.l; k=data['action']; cid=data.get('cid')
    if k=='ask':
        try:
            r=await s.ask(data['q'][:500],data.get('lang','en'))
            if db.in_transaction: db.commit()
            return r
        except Exception:
            if db.in_transaction: db.rollback()
            raise
    with db:
        if k=='save':
            r=l.confirm_entry(data['pending_id'],s.pending,data.get('phone',''),data.get('agree',False))
            s.pending=None
            return r
        if k=='cancel':
            s.pending=None;s.choices=[]
            return dict(say='Cancelled.')
        if k=='cash':
            db.execute('UPDATE shop SET cash=?',(int(data['enabled']),))
            l.event('owner','CASH_SETTING',detail=str(data['enabled']))
            return dict(ok=True)
        if k=='qr':
            c=l.customer(cid); n=cents(data['amount'])
            eid=l.insert(cid,'payment',n,time.time(),'VERIFIED_BY_PAYMENT',actor='system')
            return dict(say=f"{c['name']} paid {money(n)} by QR. Payment verified.",customer_id=cid,entry_id=eid)
        if k=='balance': return l.get_balance(cid)
        if k=='risk': return l.risk_rank()
        if k=='resend':return l.send_confirmation(data['eid'])
        if k in ('correct','void'):
            s.pending=l.void_entry(data['eid']) if k=='void' else l.resolve_dispute(data['eid'],'correct_amount',data['amount'])
            return s.pending
        raise ValueError('Unknown action.')

@app.get('/state/{sid}')
async def state(sid:str,cid:int=0,after:int=-1):
    s=owner(sid); l=s.l
    customers=[dict(c) for c in db.execute('select id,name,consent,lang from customers order by id')]
    if not customers:raise ValueError('No customers in this shop.')
    cid=cid or customers[0]['id']
    rows=[dict(x,amount=money(x['amount']),date=date(x['created_at'])) for x in db.execute('select * from book where customer_id=? order by id desc',(cid,))]
    messages=[dict(x) for x in db.execute("""select m.*,c.name from messages m join book b on b.id=m.entry_id join customers c on c.id=m.customer_id
      where b.status=? and m.rowid=(select max(rowid) from messages where entry_id=b.id) order by sent desc""",(PENDING,))]
    audit=[dict(x) for x in db.execute("""select a.*,c.name,t.amount from audit a left join customers c on c.id=a.customer_id
      left join transactions t on t.id=a.entry_id order by a.id desc""")]
    notices=[]
    for x in audit:
        if after<0 or x['id']<=after:break
        ev=x['event']; name=x['name']
        if ev=='STOP': notices.append(f'{name} stopped updates.')
        if ev in ('CONFIRMED','DISPUTED','UNCONFIRMED'):
            value=money(x['amount'])
            other=json.loads(x['detail']).get('their_amount') if ev=='DISPUTED' else None
            text=f'{name} {ev.lower()} {value}.' if ev!='UNCONFIRMED' else f'{name}, {value} remains unconfirmed.'
            if other:text+=f' They say {other}.'
            notices.append(text)
    return dict(shop=l.shop,cash=l.cash,customers=customers,rows=rows,messages=messages,audit=audit[:60],notices=notices,
        balance=l.get_balance(cid),pending=s.pending,live=bool(KEY))
