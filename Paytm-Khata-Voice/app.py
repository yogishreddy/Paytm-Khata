from fastapi import FastAPI, WebSocket, Request, UploadFile, File, Form
from fastapi.responses import FileResponse, JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from urllib.parse import quote, urlencode
from collections import defaultdict
import hmac, hashlib, io, base64, qrcode, qrcode.image.svg
from fastapi.routing import APIRoute, APIWebSocketRoute
from seed import seed
from live import *
import sarvam_voice
import copilot
from i18n import norm_lang, t as i18n_t, notice_msg, qr_paid_msg, whatsapp_msg, reminder_msg, collections_brief

app=FastAPI(title='Paytm Khata Voice',version='1.0.0')
API_V1='/api/v1'
MAX_AUDIO_BYTES=int(os.getenv('MAX_AUDIO_BYTES',str(2*1024*1024)))
TOKEN_TTL=int(os.getenv('TOKEN_TTL_SECONDS',str(12*3600)))
_PUB=os.getenv('PUBLIC_BASE_URL','').strip().rstrip('/')
if _PUB:
    app.add_middleware(CORSMiddleware,allow_origins=[_PUB],allow_credentials=True,allow_methods=['GET','POST'],allow_headers=['*'])

_RATE:dict[str,list[float]]=defaultdict(list)
def _rate_ok(key:str,limit:int=60,window:int=60)->bool:
    now=time.monotonic()
    arr=[t for t in _RATE[key] if now-t<window]
    _RATE[key]=arr
    if len(arr)>=limit: return False
    arr.append(now)
    return True

def _passcode()->str:
    return os.getenv('DEMO_PASSCODE','').strip()

def _secret()->bytes:
    # AUTH_SECRET should be set in production. The fallback is tied to the
    # passcode, so changing the passcode signs everyone out.
    s=os.getenv('AUTH_SECRET','').strip()
    if s: return s.encode()
    return hashlib.sha256(('khata:'+_passcode()+':'+os.getenv('DATABASE_URL','')).encode()).digest()

def _b64(b:bytes)->str: return base64.urlsafe_b64encode(b).rstrip(b'=').decode()
def _unb64(s:str)->bytes: return base64.urlsafe_b64decode(s+'='*(-len(s)%4))

def make_token(ttl:int|None=None)->str:
    body=_b64(json.dumps({'sub':'owner','exp':int(time.time())+(ttl or TOKEN_TTL)},separators=(',',':')).encode())
    return body+'.'+_b64(hmac.new(_secret(),body.encode(),hashlib.sha256).digest())

def verify_token(tok:str)->bool:
    try:
        body,sig=tok.split('.',1)
        if not hmac.compare_digest(_unb64(sig),hmac.new(_secret(),body.encode(),hashlib.sha256).digest()): return False
        data=json.loads(_unb64(body))
        return data.get('sub')=='owner' and int(data.get('exp',0))>time.time()
    except Exception:
        return False

def is_owner_authed(req:Request|None=None,ws:WebSocket|None=None)->bool:
    code=_passcode()
    if not code: return True
    src=req or ws
    if not src: return False
    hdr=src.headers.get('x-demo-passcode','')
    if hdr and hmac.compare_digest(hdr,code): return True
    auth=src.headers.get('authorization','')
    if auth.lower().startswith('bearer ') and verify_token(auth[7:].strip()): return True
    if ws is not None and verify_token(ws.query_params.get('token','')): return True
    return verify_token(src.cookies.get('khata_auth',''))

@app.middleware('http')
async def security_headers(req:Request,call_next):
    resp=await call_next(req)
    resp.headers['X-Content-Type-Options']='nosniff'
    resp.headers['X-Frame-Options']='DENY'
    resp.headers['Referrer-Policy']='same-origin'
    resp.headers['Permissions-Policy']='microphone=(self)'
    return resp
db=connect()
seed(db)
sessions={}
_event_queues:dict[str,asyncio.Queue]={}
_last_expire=0.0
_SESSION_FIELDS=('onboard','pending','cid','choices','before','lang','pending_entry_request','pending_new_customer','duplicate_candidate','pending_customer_args','stt_seconds','tts_chars','spend_inr')
def save_session(sid,s):
    data={k:getattr(s,k) for k in _SESSION_FIELDS}
    raw=json.dumps(data,ensure_ascii=False)
    now=time.time()
    if db.execute('SELECT 1 FROM sessions WHERE sid=?',(sid,)).fetchone():
        db.execute('UPDATE sessions SET state_json=?, updated_at=? WHERE sid=?',(raw,now,sid))
    else:
        db.execute('INSERT INTO sessions(sid,state_json,updated_at) VALUES(?,?,?)',(sid,raw,now))
def load_session(sid):
    s=Session(Ledger(db))
    row=db.execute('SELECT state_json FROM sessions WHERE sid=?',(sid,)).fetchone()
    if row:
        try:
            data=json.loads(row['state_json'])
            for k in _SESSION_FIELDS:
                if k in data: setattr(s,k,data[k])
        except Exception: pass
    return s
def public_base(req:Request|None=None)->str:
    env=os.getenv('PUBLIC_BASE_URL','').strip().rstrip('/')
    if env: return env
    return str(req.base_url).rstrip('/') if req else ''
def notify_owners():
    for q in list(_event_queues.values()):
        try: q.put_nowait('update')
        except asyncio.QueueFull: pass
def owner(sid,run_expire=True):
    global _last_expire
    if sid not in sessions: sessions[sid]=load_session(sid)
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
    return dict(ok=True,live=bool(KEY),sarvam=bool(os.getenv('SARVAM_API_KEY','').strip()),voice_mode=os.getenv('VOICE_MODE',sarvam_voice.VOICE_MODE).lower())

@app.get('/ready')
async def ready():
    try:
        row=db.execute('select name from shop').fetchone()
        return dict(ok=True,db=True,shop=row[0] if row else None)
    except Exception as exc:
        return JSONResponse({'ok':False,'db':False,'error':type(exc).__name__},status_code=503)

@app.get('/auth/status')
async def auth_status(req:Request):
    return dict(required=bool(_passcode()),authenticated=is_owner_authed(req=req))

@app.post('/auth/login')
async def auth_login(req:Request,data:dict):
    ip=req.client.host if req.client else 'unknown'
    if not _rate_ok(f'login:{ip}',limit=10,window=300):
        return JSONResponse({'error':'Too many attempts. Try again later.'},status_code=429)
    code=_passcode()
    if not code:
        return dict(ok=True,required=False)
    given=str(data.get('passcode','')).strip()
    if not hmac.compare_digest(given,code):
        return JSONResponse({'error':'Invalid passcode.'},status_code=401)
    tok=make_token()
    resp=JSONResponse({'ok':True,'token':tok,'token_type':'bearer','expires_in':TOKEN_TTL})
    resp.set_cookie('khata_auth',tok,httponly=True,samesite='lax',secure=public_base(req).startswith('https://'),max_age=TOKEN_TTL)
    return resp

@app.post('/auth/logout')
async def auth_logout():
    resp=JSONResponse({'ok':True})
    resp.delete_cookie('khata_auth')
    return resp

@app.post('/admin/seed')
async def admin_seed(req:Request):
    if not is_owner_authed(req=req):
        return JSONResponse({'error':'Unauthorized'},status_code=401)
    seed(db,reset=True)
    db.execute(Ledger.JOIN_TABLE)
    db.execute(copilot.ACTIONS_TABLE); db.execute(copilot.RUNS_TABLE)
    sessions.clear()
    return dict(ok=True,seeded=True)

@app.get('/favicon.ico')
async def favicon():
    return FileResponse('web/box.svg',media_type='image/svg+xml',headers={'Cache-Control':'public, max-age=86400'})

@app.get('/sw.js')
async def sw():
    return FileResponse('web/sw.js',media_type='application/javascript',headers={'Service-Worker-Allowed':'/'})

@app.get('/export/{sid}/{cid}')
async def export_customer(sid:str,cid:int,req:Request):
    if not is_owner_authed(req=req): return JSONResponse({'error':'Unauthorized'},status_code=401)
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

# ---- Customer self sign-up by QR -------------------------------------------
def join_token()->str:
    return hmac.new(_secret(),b'join:'+str(Ledger(db).shop).encode(),hashlib.sha256).hexdigest()[:24]

def _join_ok(token:str)->bool:
    return hmac.compare_digest(token,join_token())

@app.get('/join-link/{sid}')
async def join_link(sid:str,req:Request):
    if not is_owner_authed(req=req): return JSONResponse({'error':'Unauthorized'},status_code=401)
    return dict(url=f"{public_base(req)}/join/{join_token()}",shop=Ledger(db).shop)

@app.get('/join/{token}')
async def join_page(token:str):
    if not _join_ok(token): return JSONResponse({'error':'This QR code is not valid.'},status_code=404)
    return FileResponse('web/join.html')

@app.get('/api/join/{token}')
async def join_info(token:str):
    if not _join_ok(token): return JSONResponse({'error':'This QR code is not valid.'},status_code=404)
    return dict(shop=Ledger(db).shop)

@app.post('/api/join/{token}')
async def join_submit(token:str,req:Request,data:dict):
    if not _join_ok(token): return JSONResponse({'error':'This QR code is not valid.'},status_code=404)
    ip=req.client.host if req.client else 'unknown'
    if not _rate_ok(f'join:{ip}',limit=5,window=600):
        return JSONResponse({'error':'Too many attempts. Please ask the shop.'},status_code=429)
    with db:
        r=Ledger(db).join_request(data.get('name'),data.get('phone'),str(data.get('lang','en'))[:2],bool(data.get('agree')))
    notify_owners()
    return r

def upi_link(shop:str,amount_paise:int)->str|None:
    # Only when the shop has set its own UPI ID; never a made-up one.
    vpa=os.getenv('UPI_VPA','').strip()
    if not vpa: return None
    return 'upi://pay?'+urlencode(dict(pa=vpa,pn=shop,am=f'{amount_paise/100:.2f}',cu='INR',tn='Khata payment'))

@app.get('/collections/{sid}')
async def collections(sid:str,req:Request,lang:str='en'):
    # Collections agent: today's plan, who was skipped and why, and outcomes.
    if not is_owner_authed(req=req): return JSONResponse({'error':'Unauthorized'},status_code=401)
    l=Ledger(db); p=l.collections_plan(); rep=l.collections_report()
    for x in p['plan']:
        x['message']=reminder_msg(x['name'],l.shop,x['due'],x['oldest_days'],x['tone'],x['lang'],upi_link(l.shop,x['due_paise']))
        digits=re.sub(r'\D','',str(x['phone'] or ''))[-10:]
        x['wa_url']=f"https://wa.me/91{digits}?text={quote(x['message'])}"
        x.pop('phone',None)
    return dict(**p,report=rep,say=collections_brief(len(p['plan']),p['total'],rep,lang),upi=bool(os.getenv('UPI_VPA','').strip()))

# ---- Khata Agent: daily review inbox and ask-anything --------------------
_review_lock=asyncio.Lock()

@app.post('/agent/review/{sid}')
async def agent_review(sid:str,req:Request,lang:str='en'):
    if not is_owner_authed(req=req): return JSONResponse({'error':'Unauthorized'},status_code=401)
    if _review_lock.locked(): return JSONResponse({'error':'A review is already running.'},status_code=409)
    async with _review_lock:
        agent=copilot.KhataAgent(Ledger(db),lang)
        with db:
            r=await agent.review()
    notify_owners()
    return _with_links(r)

@app.get('/agent/inbox/{sid}')
async def agent_inbox(sid:str,req:Request):
    if not is_owner_authed(req=req): return JSONResponse({'error':'Unauthorized'},status_code=401)
    return _with_links(copilot.inbox(Ledger(db)))

@app.post('/agent/ask/{sid}')
async def agent_ask(sid:str,req:Request,data:dict):
    if not is_owner_authed(req=req): return JSONResponse({'error':'Unauthorized'},status_code=401)
    q=str(data.get('q',''))[:300].strip()
    if not q: return JSONResponse({'error':'Ask a question.'},status_code=400)
    return await copilot.KhataAgent(Ledger(db),str(data.get('lang','en'))[:2]).ask(q)

async def _ask(s,q:str,lang:str)->dict:
    # Open questions go to the Khata Agent; entries and simple lookups stay instant.
    s.start(q,lang)
    if copilot.KEY and not s.onboard and wants_agent(s,q):
        r=await copilot.KhataAgent(Ledger(db),detect_utterance_lang(q,lang)).ask(q)
        if r['mode']!='basic':
            s.provider='agent'
            return dict(say=r['answer'],agent=True,steps=[t['tool'] for t in r['trace']])
    return await s.ask(q,lang)

def _with_links(r:dict)->dict:
    # WhatsApp links are built here, so phone numbers never reach the model.
    l=Ledger(db)
    for a in r.get('actions',[]):
        if a['kind']=='reminder':
            c=l.customer(a['customer_id'])
            pay=upi_link(l.shop,a.get('due_paise',0))
            text=a['message']+(f' {pay}' if pay else '')
            digits=re.sub(r'\D','',str(c['phone'] or ''))[-10:]
            a['wa_url']=f"https://wa.me/91{digits}?text={quote(text)}"
    return r

@app.get('/risk/{sid}')
async def risk_all(sid:str,req:Request):
    # Advisory only: every customer's repayment pattern, highest concern first.
    if not is_owner_authed(req=req): return JSONResponse({'error':'Unauthorized'},status_code=401)
    l=Ledger(db)
    ranks=sorted((l.score(c[0]) for c in db.execute('SELECT id FROM customers')),key=lambda r:-r['score'])
    return dict(customers=ranks,advisory=True)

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
    notify_owners()
    return dict(ok=True)

@app.get('/qr/{token}')
async def qr_svg(token:str,req:Request):
    url=f"{public_base(req)}/c/{token}"
    img=qrcode.make(url,image_factory=qrcode.image.svg.SvgPathImage,box_size=8,border=2)
    buf=io.BytesIO()
    img.save(buf)
    return Response(content=buf.getvalue(),media_type='image/svg+xml',headers={'Cache-Control':'public, max-age=300'})

@app.get('/events/{sid}')
async def events(sid:str,req:Request):
    if not is_owner_authed(req=req): return JSONResponse({'error':'Unauthorized'},status_code=401)
    q:asyncio.Queue=asyncio.Queue(maxsize=16)
    _event_queues[sid]=q
    async def gen():
        try:
            yield 'data: connected\n\n'
            while True:
                try:
                    msg=await asyncio.wait_for(q.get(),timeout=20)
                    yield f'data: {msg}\n\n'
                except asyncio.TimeoutError:
                    yield ': ping\n\n'
        finally:
            _event_queues.pop(sid,None)
    return StreamingResponse(gen(),media_type='text/event-stream',headers={'Cache-Control':'no-cache','X-Accel-Buffering':'no'})

@app.websocket('/live/{sid}')
async def live(ws:WebSocket,sid:str,lang:str='en'):
    if not is_owner_authed(ws=ws):
        await ws.close(code=4401)
        return
    await proxy(ws,owner(sid),lang)

@app.post('/voice/sarvam')
@app.post('/voice/sarvam/{sid}')
async def voice_sarvam(req:Request,sid:str='default',audio:UploadFile=File(...),lang:str=Form('unknown')):
    if not is_owner_authed(req=req): return JSONResponse({'error':'Unauthorized'},status_code=401)
    ip=req.client.host if req.client else 'unknown'
    if not _rate_ok(f'sarvam:{ip}',limit=30,window=60):
        return JSONResponse({'failover':True,'error':'Rate limit reached'},status_code=429)
    # Sarvam wants te-IN style codes; accept the short te/hi/en too.
    lang={'te':'te-IN','hi':'hi-IN','en':'en-IN'}.get((lang or '').strip().lower(),lang or 'unknown')
    s=owner(sid)
    audio_bytes=await audio.read(MAX_AUDIO_BYTES+1)
    if len(audio_bytes)>MAX_AUDIO_BYTES:
        return JSONResponse({'error':'Audio too large'},status_code=413)
    t0=time.perf_counter(); timing={}
    try:
        transcript,detected,stt_sec=await sarvam_voice.sarvam_stt(audio_bytes,audio.filename or 'audio.wav',lang)
    except Exception as exc:
        return JSONResponse({'failover':True,'error':f'Sarvam STT unavailable: {type(exc).__name__}'},status_code=503)
    if not transcript:
        return JSONResponse({'transcript':'','result':{'say':i18n_t('didnt_catch',lang)},'usage':dict(stt_seconds=round(stt_sec,2),tts_chars=0,spend_inr=sarvam_voice.calc_spend_inr(stt_sec,0),total_spend_inr=s.spend_inr)})
    timing['stt']=round((time.perf_counter()-t0)*1000)
    normalized=norm(transcript)
    t1=time.perf_counter()
    try:
        r=await _ask(s,normalized,detected or lang)
        if db.in_transaction: db.commit()
    except Exception:
        if db.in_transaction: db.rollback()
        raise
    timing['agent']=round((time.perf_counter()-t1)*1000)
    reply=r.get('say','')
    tts_lang=sarvam_voice.detect_tts_lang(reply,detected or lang)
    t2=time.perf_counter()
    audio_b64=None; tts_chars=0; cached=False
    try:
        audio_b64,tts_chars,cached=await sarvam_voice.sarvam_tts(reply,tts_lang)
    except Exception as exc:
        return JSONResponse({'failover':True,'transcript':transcript,'result':r,'error':f'Sarvam TTS unavailable: {type(exc).__name__}'},status_code=503)
    timing['tts']=round((time.perf_counter()-t2)*1000)
    timing['total']=round((time.perf_counter()-t0)*1000)
    spend=sarvam_voice.calc_spend_inr(stt_sec,tts_chars)
    s.stt_seconds=round(s.stt_seconds+stt_sec,2)
    s.tts_chars+=tts_chars
    s.spend_inr=round(s.spend_inr+spend,4)
    with db: save_session(sid,s)
    return dict(transcript=transcript,normalized=normalized,result=r,audio=audio_b64,audio_mime='audio/mpeg',lang=tts_lang,timing_ms=timing,provider=getattr(s,'provider',None),
        usage=dict(stt_seconds=round(stt_sec,2),tts_chars=tts_chars,cached=cached,spend_inr=spend,total_spend_inr=s.spend_inr,total_stt_seconds=s.stt_seconds,total_tts_chars=s.tts_chars))

@app.post('/owner/{sid}')
async def action(sid:str,req:Request,data:dict):
    if not is_owner_authed(req=req): return JSONResponse({'error':'Unauthorized'},status_code=401)
    ip=req.client.host if req.client else 'unknown'
    if not _rate_ok(f'owner:{ip}',limit=120,window=60):
        return JSONResponse({'error':'Too many requests. Please slow down.'},status_code=429)
    s=owner(sid); l=s.l; k=data['action']; cid=data.get('cid'); req_lang=norm_lang(data.get('lang',s.lang))
    s.lang=req_lang
    if k=='guide_customer':
        # "Add customer" button: the agent walks the owner through name, phone and consent by voice.
        s.lang=req_lang; r=s.start_guide()
        save_session(sid,s)
        if db.in_transaction: db.commit()
        return r
    if k=='ask':
        try:
            r=await _ask(s,data['q'][:500],req_lang)
            if isinstance(r,dict) and s.trace:
                r=dict(r,trace=[dict(tool=t['tool'],result={kk:vv for kk,vv in t['result'].items() if kk!='say'}) for t in s.trace])
            save_session(sid,s)
            if db.in_transaction: db.commit()
            return r
        except Exception:
            if db.in_transaction: db.rollback()
            raise
    with db:
        try:
            if k=='save':
                if s.pending and s.pending.get('kind')=='customer':
                    r=l.confirm_customer(data['pending_id'],s.pending,data.get('phone',''),data.get('agree',False),language=req_lang)
                    s.pending=None; s.cid=r['customer_id']; s.choices=[]; s.duplicate_candidate=None
                    if s.pending_entry_request:
                        req=s.pending_entry_request; s.pending_entry_request=None
                        s.pending=l.propose_entry(s.cid,req['type'],req['amount'])
                        return localized(s.pending,req_lang)
                    return localized(r,req_lang)
                r=l.confirm_entry(data['pending_id'],s.pending,data.get('phone',''),data.get('agree',False))
                s.pending=None
                return localized(r,req_lang)
            if k=='cancel':
                s.onboard=None;s.pending=None;s.choices=[];s.pending_entry_request=None;s.pending_new_customer=None;s.duplicate_candidate=None
                return dict(say=i18n_t('cancelled',req_lang))
            if k=='cash':
                db.execute('UPDATE shop SET cash=?',(int(data['enabled']),))
                l.event('owner','CASH_SETTING',detail=str(data['enabled']))
                return dict(ok=True)
            if k=='qr':
                c=l.customer(cid); n=cents(data['amount'])
                eid=l.insert(cid,'payment',n,time.time(),'VERIFIED_BY_PAYMENT',actor='system')
                return dict(say=qr_paid_msg(c['name'],money(n),req_lang),customer_id=cid,entry_id=eid)
            if k=='balance': return localized(l.get_balance(cid),req_lang)
            if k=='risk': return localized(l.risk_rank(),req_lang)
            if k=='agent_action':
                return copilot.decide(l,str(data.get('id','')),bool(data.get('approve')))
            if k=='reminder_sent':
                return l.record_reminder(int(data['cid']),str(data.get('tone','gentle'))[:10])
            if k in ('approve_join','reject_join'):
                r=l.decide_join(str(data.get('rid','')),k=='approve_join')
                if r.get('customer_id'): s.cid=r['customer_id']
                return localized(r,req_lang)
            if k=='resend': return localized(l.send_confirmation(data['eid']),req_lang)
            if k in ('correct','void'):
                s.pending=l.void_entry(data['eid']) if k=='void' else l.resolve_dispute(data['eid'],'correct_amount',data['amount'])
                return localized(s.pending,req_lang)
            raise ValueError('Unknown action.')
        finally:
            save_session(sid,s)

@app.get('/state/{sid}')
async def state(sid:str,req:Request,cid:int=0,after:int=-1,lang:str='en'):
    if not is_owner_authed(req=req): return JSONResponse({'error':'Unauthorized'},status_code=401)
    s=owner(sid); l=s.l; req_lang=norm_lang(lang); base=public_base(req)
    customers=[dict(c) for c in db.execute('select id,name,consent,lang,phone from customers order by id')]
    if not customers:raise ValueError('No customers in this shop.')
    # One query for every customer's balance, for the app's customer list.
    sums={r['customer_id']:r for r in db.execute("""select customer_id,
        sum(case when type='credit' then amount else -amount end) due,
        sum(case when status='PENDING_CONFIRMATION' then 1 else 0 end) waiting,
        sum(case when status='DISPUTED' then 1 else 0 end) disputed
      from book where status not in ('VOID','SUPERSEDED') group by customer_id""")}
    total_due=0
    for c in customers:
        r=sums.get(c['id']); due=int(r['due'] or 0) if r else 0
        total_due+=max(due,0)
        c.update(due=money(due),due_paise=due,waiting=int(r['waiting'] or 0) if r else 0,disputed=int(r['disputed'] or 0) if r else 0)
    cid=cid or customers[0]['id']
    rows=[dict(x,amount=money(x['amount']),date=date(x['created_at']),ts=x['created_at']) for x in db.execute('select * from book where customer_id=? order by id desc',(cid,))]
    awaiting_count=db.execute("select count(*) from book where status=?",(PENDING,)).fetchone()[0]
    selected_risk=l.score(cid)
    raw_msgs=[dict(x,amount=money(x['amount']),date=date(x['created_at']),type=x['type'],lang=x['lang'],phone=x['phone']) for x in db.execute("""select m.*,c.name,c.lang,c.phone,b.amount,b.created_at,b.type from messages m join book b on b.id=m.entry_id join customers c on c.id=m.customer_id
      where b.status=? and m.sent=(select max(m2.sent) from messages m2 where m2.entry_id=b.id) order by sent desc""",(PENDING,))]
    messages=[]
    for m in raw_msgs:
        link_url=f"{base}/c/{m['token']}"
        wa_text=whatsapp_msg(l.shop,m['type'],m['amount'],m['date'],link_url,m.get('lang') or 'en')
        digits=re.sub(r'\D','',m.get('phone') or '')
        if len(digits)==10: digits='91'+digits
        wa_url=f"https://wa.me/{digits}?text={quote(wa_text)}" if digits else f"https://wa.me/?text={quote(wa_text)}"
        messages.append(dict(m,url=link_url,wa_url=wa_url))
    audit=[dict(x) for x in db.execute("""select a.*,c.name,t.amount from audit a left join customers c on c.id=a.customer_id
      left join transactions t on t.id=a.entry_id order by a.id desc""")]
    notices=[]
    for x in audit:
        if after<0 or x['id']<=after:break
        ev=x['event']; name=x['name']
        if ev=='STOP': notices.append(notice_msg('STOP',name,lang=req_lang))
        if ev in ('CONFIRMED','DISPUTED','UNCONFIRMED'):
            value=money(x['amount'])
            other=json.loads(x['detail']).get('their_amount') if ev=='DISPUTED' else None
            notices.append(notice_msg(ev,name,value,other,lang=req_lang))
    return dict(shop=l.shop,cash=l.cash,customers=customers,total_due=money(total_due),rows=rows,messages=messages,audit=audit[:60],notices=notices,
        awaiting_count=awaiting_count,selected_risk=selected_risk,join_requests=l.join_requests(),
        balance=localized(l.get_balance(cid),req_lang),pending=localized(dict(s.pending),req_lang) if s.pending else None,live=bool(KEY),sarvam=bool(os.getenv('SARVAM_API_KEY','').strip()),
        voice_mode=os.getenv('VOICE_MODE',sarvam_voice.VOICE_MODE).lower(),
        spend=dict(stt_seconds=s.stt_seconds,tts_chars=s.tts_chars,spend_inr=s.spend_inr))

# Versioned API for the mobile apps: every JSON route is also served under /api/v1.
def _add_v1_routes():
    for r in list(app.routes):
        if r.path.startswith('/api/') or r.path in ('/','/sw.js','/favicon.ico') or r.path.startswith(('/user','/c/','/web')): continue
        if isinstance(r,APIRoute):
            app.add_api_route(API_V1+r.path,r.endpoint,methods=list(r.methods),name='v1_'+r.name,tags=['v1'])
        elif isinstance(r,APIWebSocketRoute):
            app.add_api_websocket_route(API_V1+r.path,r.endpoint,name='v1_'+r.name)
_add_v1_routes()
