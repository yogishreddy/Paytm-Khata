const $=id=>document.getElementById(id),sid=crypto.randomUUID(),esc=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
let cid=0,after=-1,state,seq=0,first=true,busy=false,refreshing=false
const LANG_KEY='khata_lang'
function langCode(){return ($('lang')?.value||'en-IN').slice(0,2)}
function localeTag(){const l=langCode();return l==='hi'?'hi-IN':l==='te'?'te-IN':'en-IN'}
function tr(k,vars={}){
 let s=(window.KHATA_I18N?.[langCode()]||window.KHATA_I18N?.en||{})[k]||k
 for(const [a,b] of Object.entries(vars))s=s.replaceAll('{'+a+'}',b)
 return s
}
function formatShortDate(ts,iso){
 if(ts){
  try{return new Intl.DateTimeFormat(localeTag(),{day:'numeric',month:'short'}).format(new Date(ts*1000))}catch{}
 }
 if(iso){
  try{return new Intl.DateTimeFormat(localeTag(),{day:'numeric',month:'short'}).format(new Date(iso+'T00:00:00'))}catch{}
 }
 return iso||''
}
function applyI18n(){
 const l=langCode();document.documentElement.lang=l
 for(const el of document.querySelectorAll('[data-i18n]'))el.textContent=tr(el.dataset.i18n)
 for(const el of document.querySelectorAll('[data-i18n-placeholder]'))el.placeholder=tr(el.dataset.i18nPlaceholder)
 if($('splashMsg'))$('splashMsg').textContent=tr('wakingUp')
 if(typeof mode==='function'&&typeof activeTier!=='undefined')mode(activeTier==='sarvam'?'Sarvam':activeTier==='live'?'Live':'Fallback')
 if(typeof setWave==='function')setWave($('stage')?.dataset.wave||'idle')
 if(state){$('rows').dataset.key='';$('draft').dataset.key='';refresh(true).catch(()=>{})}
}
function setLang(val){
 localStorage.setItem(LANG_KEY,val)
 if($('lang'))$('lang').value=val
 applyI18n()
}
document.querySelector('.waves').innerHTML=Array.from({length:107},(_,i)=>'<i style="height:'+Math.round(5+Math.abs(Math.sin(i*.79)*Math.cos(i*.15))*94)+'px;opacity:'+(0.35+Math.abs(Math.sin(i*.37))*.65)+';animation-delay:-'+i*23+'ms"></i>').join('')
async function post(action,data={}){
 const ac=new AbortController(),t=setTimeout(()=>ac.abort(),15000)
 try{
  const r=await fetch('/owner/'+sid,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action,cid,lang:langCode(),...data}),signal:ac.signal})
  const x=await r.json()
  if(x.error)throw Error(x.error)
  return x
 }catch(e){
  if(e.name==='AbortError')throw Error(tr('timeoutErr'))
  throw e
 }finally{clearTimeout(t)}
}
function fail(e){if(typeof setWave==='function')setWave('idle');$('answer').textContent=e.message;$('extra').innerHTML='';if($('dialog').open)$('dialog').close();$('answer').scrollIntoView({block:'nearest'})}
async function run(action,data){
 if(busy)return
 busy=true;silence()
 if(typeof setWave==='function')setWave('thinking')
 try{const r=await post(action,data);$('dialog').close();await show(r,true,action)}
 catch(e){fail(e)}finally{busy=false;if(typeof setWave==='function'&&!playing?.length&&!sarvamAudio)setWave('idle')}
}
function ask(q){
 if(!q.trim()||busy)return
 $('heard').textContent=q;$('q').value='';$('answer').textContent=tr('checkingLedger');$('extra').innerHTML=''
 run('ask',{q,lang:langCode()})
}
$('ask').onsubmit=e=>{e.preventDefault();ask($('q').value)}
$('bal').onclick=()=>run('balance')
$('rank').onclick=()=>run('risk')
$('today').onclick=()=>ask(tr('todaysQuery'))
$('addCust').onclick=()=>{
 modal(tr('addCustomerBtn'),'<form id="custForm"><input id="cName" placeholder="'+esc(tr('customerNameLabel'))+'" required><input id="cPhone" type=tel placeholder="'+esc(tr('phoneOptionalShort'))+'"><button class=primary>'+esc(tr('reviewBtn'))+'</button></form>')
 $('custForm').onsubmit=e=>{e.preventDefault();const n=$('cName').value.trim(),p=$('cPhone').value.trim();$('dialog').close();ask('Add new customer '+n+(p?', phone '+p:''))}
 $('cName').focus()
}
$('addCred').onclick=()=>{
 if(!state?.balance)return
 modal(tr('addCreditBtn'),'<p>'+esc(state.balance.name)+'</p><form id="credForm"><input id="cAmt" type=number placeholder="'+esc(tr('amountPlaceholder'))+'" required min=".01" step=".01"><button class=primary>'+esc(tr('reviewBtn'))+'</button></form>')
 $('credForm').onsubmit=e=>{e.preventDefault();const a=$('cAmt').value;$('dialog').close();ask(state.balance.name+' took '+a+' on credit')}
 $('cAmt').focus()
}
$('statusHelp').onclick=()=>modal(tr('statusHelpTitle'),'<p>'+esc(tr('statusHelpBody'))+'</p>')
$('replay').onclick=()=>say($('answer').textContent)
$('customer').onchange=()=>{cid=+$('customer').value;run('balance')}
$('cash').onchange=()=>post('cash',{enabled:$('cash').checked}).then(refresh).catch(fail)
$('filter').onchange=()=>drawRows()
$('close').onclick=()=>$('dialog').close()
$('lang').onchange=()=>setLang($('lang').value)
function modal(title,html){
 $('heading').textContent=title;$('panel').innerHTML=html;$('dialog').showModal()
}
function amountBox(title,action,eid){
 modal(title,'<p>'+esc(state.balance.name)+'</p><form id="amountForm"><input id="amt" aria-label="'+esc(tr('amountPlaceholder'))+'" type=number placeholder="'+esc(tr('amountPlaceholder'))+'" required min=".01" step=".01"><button class=primary>'+esc(eid?tr('reviewBtn'):tr('simulateBtn'))+'</button></form>')
 $('amountForm').onsubmit=e=>{e.preventDefault();run(action,{eid,amount:$('amt').value})}
 $('amt').focus()
}
$('pay').onclick=()=>amountBox(tr('simulateQr'),'qr')
$('export').onclick=()=>{if(!cid)return;const a=document.createElement('a');a.href='/export/'+sid+'/'+cid;a.download='khata-customer-'+cid+'.json';a.click();setTimeout(()=>refresh(true).catch(()=>{}),400)}
$('mode').style.cursor='pointer';$('mode').title='Click to retry primary voice';$('mode').onclick=()=>{if(state?.voice_mode==='sarvam'&&state?.sarvam){sarvamMode()}else if(state?.live&&!socket?.ready){live()}}
$('log').onclick=()=>modal(tr('auditLog'),state.audit.map(x=>'<div class=audit><small>'+new Date(x.ts*1000).toLocaleString(localeTag())+' · '+x.actor+'</small><b>'+esc(x.event)+' '+(x.entry_id?'#'+x.entry_id:'')+'</b> '+esc(x.name)+'<br>'+esc(x.detail)+'</div>').join(''))
function whyBalance(r){
 const rows=(r.rows||[]).map(x=>'<li>'+esc(formatShortDate(null,x.date))+' · '+(x.type==='payment'?'−':'+')+esc(x.amount)+' · '+esc(labelText(label(x.status)))+'</li>').join('')
 return '<details><summary>'+esc(tr('whyBalance'))+'</summary><p>'+esc(tr('whyBalanceDesc'))+'</p>'+(rows?'<ul class=why>'+rows+'</ul>':'<p>'+esc(tr('noActiveEntries'))+'</p>')+'</details>'
}
function whyAnswer(r,actionName){
 const tools=(r.trace&&r.trace.length)?r.trace.map(t=>t.tool):actionName?[actionName]:[]
 const traceRows=(r.trace||[]).flatMap(t=>t.result?.rows||[])
 const rows=(r.rows||traceRows).map(x=>'<li>'+esc(formatShortDate(null,x.date))+' · '+(x.type==='payment'?'−':'+')+esc(x.amount)+' · '+esc(labelText(label(x.status)))+'</li>').join('')
 if(!tools.length&&!rows)return ''
 return '<details class=why-answer><summary>'+esc(tr('whyAnswer'))+'</summary>'+(tools.length?'<p><b>'+esc(tr('toolUsed'))+':</b> '+esc(tools.join(', '))+'</p>':'')+(rows?'<p><b>'+esc(tr('ledgerRows'))+':</b></p><ul class=why>'+rows+'</ul>':'')+'</details>'
}
async function show(r,voice,actionName=''){
 if(r.customer_id&&cid!==r.customer_id){cid=r.customer_id;$('filter').value=''}
 if(r.say)$('answer').textContent=r.say
 if(voice)say(r.say)
 let html=''
 if(r.total)html=whyBalance(r)
 if(r.choices)html=r.choices.map(x=>'<button data-choice="'+esc(x.name)+'">'+esc(x.name)+'</button>').join('')+(r.duplicate_customer?'<button data-choice="add new">'+esc(tr('addAsNewBtn',{name:r.duplicate_customer}))+'</button>':'')
 if(r.ask_add_customer)html='<button data-choice="yes">'+esc(tr('addNewCustomerBtn',{name:r.ask_add_customer}))+'</button>'
 if(r.ranks||r.reasons)html=(r.ranks||[r]).map(x=>'<div class=audit><b>'+esc(x.name)+' · '+x.score+' / 100 · '+esc(riskLabelText(x.label))+'</b><p>'+esc(x.reasons.join(' · '))+'</p><small>'+esc(x.share==null?tr('noRecentCredit'):x.share+tr('pctConfirmed'))+' · '+x.disputes+' '+esc(tr('disputesExcluded'))+'</small></div>').join('')+'<details><summary>'+esc(tr('whyScores'))+'</summary><p>'+esc(tr('whyScoresDesc'))+'</p></details>'
 if(r.statuses)html=r.statuses.map(x=>'<p>'+esc(x.amount)+' · '+esc(labelText(label(x.status)))+'</p>').join('')
 html+=whyAnswer(r,actionName)
 $('extra').innerHTML=html
 for(const b of $('extra').querySelectorAll('button'))b.onclick=()=>ask(b.dataset.choice)
 await refresh(true)
 if(r.choices||r.ranks||r.blocked)$('answer').scrollIntoView({block:'nearest'})
}
function label(s){return s==='PENDING_CONFIRMATION'?'Pending':s[0]+s.slice(1).toLowerCase().replaceAll('_',' ')}
function labelText(enLabel){
 const map={Confirmed:'confirmed',Pending:'pending',Unconfirmed:'unconfirmed',Disputed:'disputed','Verified by payment':'verifiedByPayment',Void:'void',Superseded:'superseded'}
 return tr(map[enLabel]||enLabel)
}
function riskLabelText(lbl){
 if(lbl==='Pause new credit')return tr('riskPause')
 if(lbl==='Watch')return tr('riskWatch')
 return tr('riskOk')
}
function drawRisk(rk){
 const el=$('riskBanner')
 if(!el)return
 if(!rk){el.hidden=true;return}
 el.hidden=false
 const cls=rk.label==='Pause new credit'?'risk-pause':rk.label==='Watch'?'risk-watch':'risk-ok'
 el.innerHTML='<span class="risk-pill '+cls+'">'+esc(riskLabelText(rk.label))+'</span><span>'+esc((rk.reasons&&rk.reasons[0])||'')+'</span><span class=advisory-tag>'+esc(tr('advisoryLabel'))+'</span>'
}
function drawRows(){
 const filter=$('filter').value
 const html=state.rows.map(x=>{
  const status=label(x.status),statusTxt=labelText(status),old=['Void','Superseded'].includes(status),paid=x.type==='payment'
  if(filter&&(filter==='History'?!old:filter!==status))return ''
  let detail=''
  if(status==='Disputed'||status==='Confirmed'){
   let d={};try{d=JSON.parse(x.detail)}catch{}
   detail=esc([d.their_amount,d.note].filter(Boolean).join(' · '))
  }
  const vText=x.previous?tr('versionReplaces',{v:x.version}):tr('versionOriginal',{v:x.version})
  return '<article><div class=entry><span class="icon '+(paid?'paid':'')+'">'+(paid?'↙':'↗')+'</span><div><b>'+esc(tr(paid?'payment':'credit'))+'</b><small>'+esc(formatShortDate(x.ts,x.date))+'</small></div><strong>'+(paid?'−':'+')+x.amount+'</strong><span class="badge '+status+'">'+esc(statusTxt)+'</span></div>'+
  '<details><summary>'+esc(tr('versionHistory'))+'</summary><p>'+esc(vText)+(detail?' · '+detail:'')+'</p>'+
  (status==='Disputed'?'<button onclick="amountBox(\''+esc(tr('correctAmount'))+'\',\'correct\','+x.id+')">'+esc(tr('correctAmount'))+'</button>':'')+
  (['Unconfirmed','Pending'].includes(status)?'<button onclick="run(\'resend\',{eid:'+x.id+'})">'+esc(tr('resend'))+'</button>':'')+
  (!old?'<button onclick="run(\'void\',{eid:'+x.id+'})">'+esc(tr('voidEntry'))+'</button>':esc(tr('recordedInAudit')))+'</details></article>'
 }).join('')||'<p>'+esc(tr('noMatchingEntries'))+'</p>'
 if($('rows').dataset.key!==cid+'|'+filter+'|'+after+'|'+langCode()){$('rows').innerHTML=html;$('rows').dataset.key=cid+'|'+filter+'|'+after+'|'+langCode()}
}
function draft(d){
 if(!d){$('draft').hidden=true;$('draft').dataset.key='';return}
 if($('draft').dataset.key===d.pending_id+'|'+langCode())return
 $('draft').dataset.key=d.pending_id+'|'+langCode();$('draft').hidden=false
 const title=d.kind==='customer'?tr('reviewNewCustomer'):tr('reviewBeforeSaving')
 const ph=d.kind==='customer'?tr('phoneOptional'):tr('phoneRequired')
 $('draft').innerHTML='<h3>'+esc(title)+'</h3><p>'+esc(d.say)+'</p>'+(d.need_consent?'<input id=phone type=tel placeholder="'+esc(ph)+'" value="'+esc(d.phone||'')+'"><br><label><input type=checkbox id=agree> '+esc(tr('consentAgree'))+'</label>':'')+'<div class=row><button id=cancel>'+esc(tr('cancel'))+'</button><button class=primary id=save>'+esc(tr('yesConfirm'))+'</button></div>'
 $('save').onclick=()=>run('save',{pending_id:d.pending_id,phone:$('phone')?.value,agree:$('agree')?.checked})
 $('cancel').onclick=()=>run('cancel')
 $('draft').scrollIntoView({block:'nearest'})
}
async function refresh(force=false){
 const n=++seq
 const x=await (await fetch('/state/'+sid+'?cid='+cid+'&after='+after+'&lang='+langCode())).json()
 if(n!==seq)return
 if(x.error)throw Error(x.error)
 const last=x.audit[0]?.id||0
 if(force!==true&&!first&&last===after&&x.pending?.pending_id===state.pending?.pending_id&&state.balance.customer_id===cid)return
 state=x;after=last;cid=x.balance.customer_id
 $('shop').textContent=x.shop
 if($('awaitingPill'))$('awaitingPill').textContent=tr('awaitingCustomer')+': '+(x.awaiting_count??0)
 $('customer').innerHTML=x.customers.map(c=>'<option value="'+c.id+'">'+esc(c.name)+(c.consent<0?' · '+tr('stopTag'):(!c.phone?' · '+tr('noPhoneTag'):''))+'</option>').join('')
 $('customer').value=cid;$('cash').checked=x.cash
 $('avatar').textContent=x.balance.name.split(' ').map(a=>a[0]).join('').slice(0,2)
 $('total').textContent=x.balance.total
 $('split').innerHTML=['Confirmed','Unconfirmed','Disputed'].map(k=>'<div class='+k+'><small>'+esc(tr(k.toLowerCase()))+'</small><b>'+x.balance[k.toLowerCase()]+'</b></div>').join('')
 drawRisk(x.selected_risk)
 drawRows();draft(x.pending)
 $('messages').innerHTML=x.messages.map(m=>'<div class="card message"><b>'+esc(tr('confirmationCard'))+' · '+esc(m.name)+'</b><p>'+esc(m.body)+'</p><div class=row style="gap:10px;align-items:center;flex-wrap:wrap"><img src="/qr/'+esc(m.token)+'" alt="'+esc(tr('showQr'))+'" style="width:96px;height:96px;border-radius:8px;background:#fff;padding:4px"><div style="display:flex;flex-direction:column;gap:6px"><a class=primary style="padding:6px 10px;border-radius:8px;text-decoration:none;font-size:13px;display:inline-block" target="_blank" rel="noopener" href="'+esc(m.wa_url)+'">'+esc(tr('sendWhatsApp'))+'</a><button type=button class=copyLink data-url="'+esc(m.url)+'">'+esc(tr('copyLink'))+'</button><a target="_blank" rel="noopener" href="/c/'+esc(m.token)+'">'+esc(tr('openCustomerPage'))+'</a></div></div></div>').join('')
 for(const b of $('messages').querySelectorAll('.copyLink'))b.onclick=async()=>{try{await navigator.clipboard.writeText(b.dataset.url);b.textContent=tr('copied');setTimeout(()=>b.textContent=tr('copyLink'),1500)}catch{}}
 if(x.spend&&$('spend')){$('spend').textContent=(activeTier==='sarvam'||x.spend.spend_inr>0)?'₹'+Number(x.spend.spend_inr).toFixed(2)+' · '+x.spend.stt_seconds+'s STT · '+x.spend.tts_chars+' chars':''}
 if(first){first=false;if(x.voice_mode==='sarvam'&&x.sarvam)sarvamMode();else if(x.voice_mode!=='fallback'&&x.live)live();$('answer').textContent=tr('readyPrompt');$('extra').innerHTML=''}
 if(x.notices.length){const t=x.notices.join(' ');$('answer').textContent=t;$('extra').innerHTML='';say(t)}
}
async function wakeHealth(){
 const sp=$('splash')
 if(!sp)return
 for(let i=0;i<30;i++){
  try{
   const r=await fetch('/health',{cache:'no-store'})
   if(r.ok){sp.hidden=true;return}
  }catch{}
  await new Promise(res=>setTimeout(res,2000))
 }
 sp.hidden=true
}
async function ensureAuth(){
 const st=await (await fetch('/auth/status')).json()
 if(!st.required||st.authenticated)return true
 return new Promise(resolve=>{
  const dlg=$('passDialog')
  $('passTitle').textContent=tr('passcodeTitle')
  $('passInput').placeholder=tr('passcodePlaceholder')
  $('passBtn').textContent=tr('passcodeSubmit')
  $('passErr').textContent=''
  dlg.showModal()
  $('passForm').onsubmit=async e=>{
   e.preventDefault()
   const r=await fetch('/auth/login',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({passcode:$('passInput').value})})
   if(r.ok){dlg.close();resolve(true)}
   else{$('passErr').textContent=tr('passcodeInvalid')}
  }
 })
}
window.addEventListener('DOMContentLoaded',async()=>{
 if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js').catch(()=>{})
 const saved=localStorage.getItem(LANG_KEY)
 if(saved){$('lang').value=saved;applyI18n()}
 else{
  $('lang').value='te-IN';applyI18n()
  const dlg=$('langDialog')
  if(dlg){
   await new Promise(res=>{
    dlg.showModal()
    for(const b of dlg.querySelectorAll('.langPick'))b.onclick=()=>{setLang(b.dataset.lang);dlg.close();res()}
   })
  }
 }
 await wakeHealth()
 await ensureAuth()
 refresh().catch(fail)
 try{
  const es=new EventSource('/events/'+sid)
  es.onmessage=e=>{if(e.data==='update')refresh(true).catch(()=>{})}
 }catch{}
 setInterval(()=>{if(refreshing)return;refreshing=true;refresh().catch(()=>{}).finally(()=>{refreshing=false})},4000)
})
