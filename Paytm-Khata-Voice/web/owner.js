const $=id=>document.getElementById(id),sid=crypto.randomUUID(),esc=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;')
let cid=0,after=-1,state,seq=0,first=true,busy=false,refreshing=false
document.querySelector('.waves').innerHTML=Array.from({length:107},(_,i)=>'<i style="height:'+Math.round(5+Math.abs(Math.sin(i*.79)*Math.cos(i*.15))*94)+'px;opacity:'+(0.35+Math.abs(Math.sin(i*.37))*.65)+';animation-delay:-'+i*23+'ms"></i>').join('')
async function post(action,data={}){
 const ac=new AbortController(),t=setTimeout(()=>ac.abort(),15000)
 try{
  const r=await fetch('/owner/'+sid,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action,cid,...data}),signal:ac.signal})
  const x=await r.json()
  if(x.error)throw Error(x.error)
  return x
 }catch(e){
  if(e.name==='AbortError')throw Error('Request timed out. Please try again.')
  throw e
 }finally{clearTimeout(t)}
}
function fail(e){$('answer').textContent=e.message;$('extra').innerHTML='';if($('dialog').open)$('dialog').close();$('answer').scrollIntoView({block:'nearest'})}
async function run(action,data){
 if(busy)return
 busy=true;silence()
 try{const r=await post(action,data);$('dialog').close();await show(r,true)}
 catch(e){fail(e)}finally{busy=false}
}
function ask(q){
 if(!q.trim()||busy)return
 $('heard').textContent=q;$('q').value='';$('answer').textContent='Checking the ledger…';$('extra').innerHTML=''
 run('ask',{q,lang:$('lang').value})
}
$('ask').onsubmit=e=>{e.preventDefault();ask($('q').value)}
$('bal').onclick=()=>run('balance')
$('rank').onclick=()=>run('risk')
$('today').onclick=()=>ask('Show credit and payments today')
$('replay').onclick=()=>say($('answer').textContent)
$('customer').onchange=()=>{cid=+$('customer').value;run('balance')}
$('cash').onchange=()=>post('cash',{enabled:$('cash').checked}).then(refresh).catch(fail)
$('filter').onchange=()=>drawRows()
$('close').onclick=()=>$('dialog').close()
function modal(title,html){
 $('heading').textContent=title;$('panel').innerHTML=html;$('dialog').showModal()
}
function amountBox(title,action,eid){
 modal(title,'<p>'+esc(state.balance.name)+'</p><form id="amountForm"><input id="amt" aria-label="Amount" type=number placeholder="₹ Amount" required min=".01" step=".01"><button class=primary>'+(eid?'Review':'Simulate')+'</button></form>')
 $('amountForm').onsubmit=e=>{e.preventDefault();run(action,{eid,amount:$('amt').value})}
 $('amt').focus()
}
$('pay').onclick=()=>amountBox('Simulate QR payment','qr')
$('export').onclick=()=>{if(!cid)return;const a=document.createElement('a');a.href='/export/'+sid+'/'+cid;a.download='khata-customer-'+cid+'.json';a.click();setTimeout(()=>refresh(true).catch(()=>{}),400)}
$('mode').style.cursor='pointer';$('mode').title='Click to retry Live voice';$('mode').onclick=()=>{if(state?.live&&!socket?.ready)live()}
$('log').onclick=()=>modal('Audit log',state.audit.map(x=>'<div class=audit><small>'+new Date(x.ts*1000).toLocaleString('en-IN')+' · '+x.actor+'</small><b>'+esc(x.event)+' '+(x.entry_id?'#'+x.entry_id:'')+'</b> '+esc(x.name)+'<br>'+esc(x.detail)+'</div>').join(''))
function whyBalance(r){
 const rows=(r.rows||[]).map(x=>'<li>#'+x.id+' · '+x.date+' · '+(x.type==='payment'?'−':'+')+esc(x.amount)+' · '+label(x.status)+'</li>').join('')
 return '<details><summary>Why this balance?</summary><p>Credit adds to the balance and payments reduce it. Pending entries count as unconfirmed. Voided and replaced versions are excluded.</p>'+(rows?'<ul class=why>'+rows+'</ul>':'<p>No active entries yet.</p>')+'</details>'
}
async function show(r,voice){
 if(r.customer_id&&cid!==r.customer_id){cid=r.customer_id;$('filter').value=''}
 if(r.say)$('answer').textContent=r.say
 if(voice)say(r.say)
 let html=''
 if(r.total)html=whyBalance(r)
 if(r.choices)html=r.choices.map(x=>'<button data-choice="'+esc(x.name)+'">'+esc(x.name)+'</button>').join('')
 if(r.ranks||r.reasons)html=(r.ranks||[r]).map(x=>'<div class=audit><b>'+esc(x.name)+' · '+x.score+' / 100 · '+x.label+'</b><p>'+esc(x.reasons.join(' · '))+'</p><small>'+(x.share==null?'No recent credit':x.share+'% confirmed')+' · '+x.disputes+' disputes excluded</small></div>').join('')+'<details><summary>Why these scores?</summary><p>Outstanding amount, age, payment gaps, repayment ratio, late settlements, typical monthly credit and confirmed share. Disputes are excluded. You decide.</p></details>'
 if(r.statuses)html=r.statuses.map(x=>'<p>#'+x.entry_id+' · '+x.amount+' · '+label(x.status)+'</p>').join('')
 $('extra').innerHTML=html
 for(const b of $('extra').querySelectorAll('button'))b.onclick=()=>ask(b.dataset.choice)
 await refresh(true)
 if(r.choices||r.ranks||r.blocked)$('answer').scrollIntoView({block:'nearest'})
}
function label(s){return s==='PENDING_CONFIRMATION'?'Pending':s[0]+s.slice(1).toLowerCase().replaceAll('_',' ')}
function drawRows(){
 const filter=$('filter').value
 const html=state.rows.map(x=>{
  const status=label(x.status),old=['Void','Superseded'].includes(status),paid=x.type==='payment'
  if(filter&&(filter==='History'?!old:filter!==status))return ''
  let detail=''
  if(status==='Disputed'||status==='Confirmed'){
   let d={};try{d=JSON.parse(x.detail)}catch{}
   detail=esc([d.their_amount,d.note].filter(Boolean).join(' · '))
  }
  return '<article><div class=entry><span class="icon '+(paid?'paid':'')+'">'+(paid?'↙':'↗')+'</span><div><b>'+(paid?'Payment':'Credit')+'</b><small>'+x.date+'</small></div><strong>'+(paid?'−':'+')+x.amount+'</strong><span class="badge '+status+'">'+status+'</span></div>'+
  '<details><summary>#'+x.id+' · v'+x.version+(x.previous?' · replaces #'+x.previous:'')+(detail?' · '+detail:'')+'</summary>'+
  (status==='Disputed'?'<button onclick="amountBox(\'Correct amount\',\'correct\','+x.id+')">Correct amount</button>':'')+
  (['Unconfirmed','Pending'].includes(status)?'<button onclick="run(\'resend\',{eid:'+x.id+'})">Resend</button>':'')+
  (!old?'<button onclick="run(\'void\',{eid:'+x.id+'})">Void entry</button>':'Recorded in audit log')+'</details></article>'
 }).join('')||'<p>No matching entries.</p>'
 if($('rows').dataset.key!==cid+'|'+filter+'|'+after){$('rows').innerHTML=html;$('rows').dataset.key=cid+'|'+filter+'|'+after}
}
function draft(d){
 if(!d){$('draft').hidden=true;$('draft').dataset.key='';return}
 if($('draft').dataset.key===d.pending_id)return
 $('draft').dataset.key=d.pending_id;$('draft').hidden=false
 $('draft').innerHTML='<h3>Review before saving</h3><p>'+esc(d.say)+'</p>'+(d.need_consent?'<input id=phone type=tel placeholder="Customer mobile number"><br><label><input type=checkbox id=agree> Customer agrees to receive updates</label>':'')+'<div class=row><button id=cancel>Cancel</button><button class=primary id=save>Yes, confirm</button></div>'
 $('save').onclick=()=>run('save',{pending_id:d.pending_id,phone:$('phone')?.value,agree:$('agree')?.checked})
 $('cancel').onclick=()=>run('cancel')
 $('draft').scrollIntoView({block:'nearest'})
}
async function refresh(force=false){
 const n=++seq
 const x=await (await fetch('/state/'+sid+'?cid='+cid+'&after='+after)).json()
 if(n!==seq)return
 if(x.error)throw Error(x.error)
 const last=x.audit[0]?.id||0
 if(force!==true&&!first&&last===after&&x.pending?.pending_id===state.pending?.pending_id&&state.balance.customer_id===cid)return
 state=x;after=last;cid=x.balance.customer_id
 $('shop').textContent=x.shop
 $('customer').innerHTML=x.customers.map(c=>'<option value="'+c.id+'">'+esc(c.name)+(c.consent<0?' · STOP':'')+'</option>').join('')
 $('customer').value=cid;$('cash').checked=x.cash
 $('avatar').textContent=x.balance.name.split(' ').map(a=>a[0]).join('').slice(0,2)
 $('total').textContent=x.balance.total
 $('split').innerHTML=['Confirmed','Unconfirmed','Disputed'].map(k=>'<div class='+k+'><small>'+k+'</small><b>'+x.balance[k.toLowerCase()]+'</b></div>').join('')
 drawRows();draft(x.pending)
 $('messages').innerHTML=x.messages.map(m=>'<div class="card message"><b>Mock SMS · '+esc(m.name)+'</b><p>'+esc(m.body)+'</p><a target="_blank" rel="noopener" href="/c/'+m.token+'">Open customer page ↗</a></div>').join('')
 if(first){first=false;if(x.live)live();$('answer').textContent=x.balance.say;$('extra').innerHTML=whyBalance(x.balance)}
 if(x.notices.length){const t=x.notices.join(' ');$('answer').textContent=t;$('extra').innerHTML='';say(t)}
}
window.addEventListener('DOMContentLoaded',()=>{refresh().catch(fail);setInterval(()=>{if(refreshing)return;refreshing=true;refresh().catch(()=>{}).finally(()=>{refreshing=false})},1800)})
