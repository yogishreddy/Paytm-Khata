'use strict';

function createReceiptDesk({api, money, el, esc, speak, refreshAll, toast, language, voice, mic, openManualEntry, openVoidReview}) {
  const root = el('receipt-desk');
  const samples={
    'te-IN':'రవి మూడు వందలు సరుకులకు, ఏడు వందలు పాత బాకీకి',
    'hi-IN':'रवि तीन सौ सामान, सात सौ पुराना उधार',
    'en-IN':'Ravi paid 1000, 300 for groceries, rest old balance'
  };
  let data, receipt, generation = 0;
  const post = (url, body) => api('/api/receipts'+url,{method:'POST',body:JSON.stringify(body)});
  const cents = n => Math.round(Number(n)*100);
  const cash = n => money(n/100);
  const valid = s => /^\d{1,10}(?:\.\d{1,2})?$/.test(s);
  const row = (label,value) => '<div class="rd-line"><span>'+label+'</span><b>'+value+'</b></div>';
  function clear(){
    generation++; receipt=null; data=null; root.replaceChildren();
  }
  function error(e) {
    if(el('rd-error'))el('rd-error').textContent=e.message;
    toast(e.message,'err');
  }
  async function load(){
    clear();
    const request=generation;
    root.textContent='Reading shop ledger…';
    try {
      const response=await api('/api/receipts');
      if(request!==generation)return;
      data=response; render();
    } catch(e){
      if(request===generation){
        root.innerHTML='<button class="btn ghost wide">Retry loading payments</button>';
        root.firstChild.onclick=load; error(e);
      }
    }
  }
  function render(){
    ++generation;
    receipt=null;
    const today=data.today;
    const pending=data.receipts.filter(r=>!r.payment_id&&r.status==='SUCCESS');
    root.innerHTML=`
      <div class="rd-hero">
        <div class="rd-line"><span class="rd-cap">DAY BOOK · IST</span><button id="rd-refresh" aria-label="Refresh ledger">↻ Refresh</button></div>
        <div class="rd-value">${money(today.sales)}</div>
        <span>Sales from split receipts today</span>
        <div class="rd-stats"><div>Debt collected<b>${money(today.repaid)}</b></div><div>New credit<b>${money(today.credit)}</b></div></div>
      </div>
      <button id="rd-close" class="rd-close">Reconcile today’s sales <span>→</span></button>
      <div class="rd-line rd-title"><h2>Khata receipts</h2><button class="rd-link" id="rd-add">＋ Add receipt</button></div>
      <div class="rd-help">Manual or simulated records · Select a receipt that includes an old debt payment.</div>
      <form id="rd-new" class="rd-card" hidden>
        <div id="rd-receipt-fields">
          <label>Unique reference<input id="rd-ref" required maxlength="40" placeholder="QR-1043"></label>
          <label>Amount received (₹)<input id="rd-total" required inputmode="decimal" placeholder="1000"></label>
          <button class="btn primary wide">Review receipt</button>
        </div>
        <div id="rd-receipt-review" hidden></div>
      </form>
      <p id="rd-error" role="alert"></p>
      <div class="rd-list">${data.receipts.map((r,i)=>`
        <button class="rd-item" data-index="${i}" ${r.status!=='SUCCESS'?'disabled':''}>
          <span class="rd-icon">${r.payment_id?'✓':r.status==='SUCCESS'?'↙':'◷'}</span>
          <span class="rd-ref"><b>${esc(r.reference)}</b><small>${r.payment_id?esc(r.name)+' · Posted':r.status==='SUCCESS'?'Ready to split':r.status}</small></span>
          <b>${money(r.amount)}</b><span>${r.status==='SUCCESS'?'›':''}</span>
        </button>`).join('')||'<p class="rd-help">Add a receipt to start.</p>'}</div>
      <p class="rd-help">${pending.length} ready to split · Showing up to 100 recent receipts. No bank connection.</p>`;
    el('rd-refresh').onclick=load;
    el('rd-close').onclick=closeBook;
    el('rd-add').onclick=()=>{el('rd-new').hidden=!el('rd-new').hidden;el('rd-ref').focus()};
    el('rd-new').onsubmit=e=>{
      e.preventDefault();
      const reference=el('rd-ref').value.trim().toUpperCase(),amount=el('rd-total').value.trim();
      if(!/^[A-Z0-9_-]{3,40}$/.test(reference)){error(new Error('Use a 3–40 character receipt reference with letters or numbers.'));return}
      if(!valid(amount)||!cents(amount)){error(new Error('Enter a valid receipt amount with up to 2 decimal places.'));return}
      const fields=el('rd-receipt-fields'),review=el('rd-receipt-review');
      fields.hidden=true;
      review.innerHTML=`<div class="approval-notice">Manual receipt only. This does not verify a bank or Paytm payment. You will review the sale and repayment split separately before it changes a customer balance.</div>
        ${row('Reference',esc(reference))}${row('Payment received',money(Number(amount)))}
        <div class="rd-actions"><button type="button" class="btn ghost" id="rd-receipt-edit">Edit</button><button type="button" class="btn ghost" id="rd-receipt-cancel">Cancel</button></div>
        <button type="button" class="btn primary wide" id="rd-receipt-approve">Approve &amp; record receipt</button>`;
      review.hidden=false;
      el('rd-receipt-edit').onclick=()=>{review.hidden=true;fields.hidden=false;el('rd-ref').focus()};
      el('rd-receipt-cancel').onclick=()=>{el('rd-new').reset();el('rd-new').hidden=true};
      el('rd-receipt-approve').onclick=async buttonEvent=>{
        const button=buttonEvent.currentTarget;button.disabled=true;button.textContent='Recording receipt…';
        try{await post('',{amount:amount,reference:reference});toast('Receipt recorded. Review its split before posting to the ledger.');await load()}
        catch(err){
          if(err.status===409){toast(err.message,'warn');await load()}
          else{error(err);button.disabled=false;button.textContent='Approve & record receipt'}
        }
      };
    };
    for(const item of root.querySelectorAll('.rd-item'))item.onclick=()=>edit(data.receipts[item.dataset.index]);
  }

  function edit(r){
    generation++; receipt=r;
    const example=samples[language()];
    const choices=data.customers.filter(c=>c.balance>0);
    const demo=r.reference==='QR-1042'&&Number(r.amount)===1000&&choices.some(c=>c.name==='Ravi');
    root.innerHTML=`<button class="rd-link rd-back" id="rd-back">← All receipts</button>
      <div class="rd-hero"><div class="rd-line"><span class="rd-cap">RECEIPT · ${esc(r.reference)}</span><strong>${r.payment_id?'Posted':'Received'}</strong></div>
      <div class="rd-value">${money(r.amount)}</div></div>
      <p id="rd-error" role="alert"></p>
      ${r.payment_id?`<div class="rd-card"><h2>${esc(r.name)}</h2>${row('Sale',money(r.sale_amount))}${row('Old debt collected',money(r.repaid))}
        <button class="btn ghost wide" id="rd-void">Void split &amp; reopen receipt</button></div>`:`
      <div class="rd-card">
        <label>What was this payment for?
        <textarea rows="2" id="rd-text" placeholder="300 for groceries, rest for old dues">${demo?example:''}</textarea></label>
        <div class="rd-actions"><button id="rd-mic" class="btn ghost">${mic} Speak</button><button id="rd-parse" class="btn primary">Suggest split</button></div>
        <p id="rd-message" class="rd-help" aria-live="polite">Give one portion or name both. Use fictional data. Browser speech may send audio off device.</p>
        <div id="rd-clarify" class="rd-actions" hidden><button class="btn ghost">New sale</button><button class="btn ghost">Old dues</button></div>
        <label>Customer with outstanding dues<select id="rd-customer"><option value="">Choose customer</option>${choices.map(c=>`<option value="${c.id}">${esc(c.name)} · ${money(c.balance)} due</option>`).join('')}</select></label>
        <div class="rd-actions"><label>New sale (₹)<input id="rd-sale" inputmode="decimal" placeholder="0"></label><label>Repayment (₹)<input id="rd-paid" inputmode="decimal" placeholder="0"></label></div>
        <div id="rd-calc" aria-live="polite"></div>
        <button class="btn primary wide" id="rd-post" disabled>Approve split &amp; post to ledger</button>
      </div>`}`;
    window.scrollTo(0,0);
    el('rd-back').onclick=render;
    if(r.payment_id){
      el('rd-void').onclick=()=>openVoidReview({
        id:r.payment_id, customer_id:r.customer_id, name:r.name, type:'payment', amount:r.repaid,
        created_at:r.transaction_created_at, receiptReference:r.reference, receiptAmount:r.amount, saleAmount:r.sale_amount
      });
      return;
    }
    const sale=el('rd-sale'), paid=el('rd-paid'), customer=el('rd-customer'), save=el('rd-post');
    const selected=()=>choices.find(c=>String(c.id)===customer.value);
    function calculate(change){
      const total=cents(r.amount);
      if(change){
        const other=change===sale?paid:sale;
        other.value=valid(change.value)&&cents(change.value)<=total?(total-cents(change.value))/100:'';
      }
      const c=selected(), a=cents(sale.value), b=cents(paid.value);
      let issue='';
      if(!valid(sale.value)||!valid(paid.value)||a+b!==total||!b)issue='Include a repayment and match the full receipt.';
      else if(!c)issue='Choose the customer to credit.';
      else if(b>cents(c.balance))issue='Repayment exceeds '+money(c.balance)+' due.';
      save.disabled=!!issue;
      el('rd-calc').innerHTML=issue?'<div class="rd-help">'+issue+'</div>':
        `<div class="rd-track"><i style="width:${100*a/total}%"></i></div>
        ${row('Sale + repayment',cash(a)+' + '+cash(b))}
        ${row(esc(c.name)+' · dues',money(c.balance)+' → '+cash(cents(c.balance)-b))}`;
    }
    const reset=()=>{el('rd-clarify').hidden=true;sale.value=paid.value=customer.value='';calculate()};
    let revision=0;
    sale.oninput=paid.oninput=e=>{revision++;el("rd-clarify").hidden=true;calculate(e.target);el('rd-message').textContent='Adjusted manually. Check both amounts.'};
    customer.onchange=()=>{revision++;calculate()};
    el('rd-text').oninput=()=>{revision++;reset();el('rd-message').textContent='Text changed. Request a fresh split.'};
    el('rd-mic').onclick=voice;
    el('rd-parse').onclick=async()=>{
      const current=++revision,view=generation;
      reset();
      try{
        const draft=await post('/'+r.id+'/interpret',{text:el('rd-text').value});
        if(current!==revision||view!==generation)return;
        customer.value=draft.customerId||'';
        sale.value=draft.sale??'';paid.value=draft.repaid??'';
        el('rd-message').textContent=draft.message;
        calculate();
        if(draft.clarify){
          const prompt=el('rd-clarify');
          prompt.hidden=false;
          [sale,paid].forEach((field,i)=>{
            prompt.children[i].onclick=()=>{
              field.value=draft.clarify;
              field.dispatchEvent(new Event('input'));
              el('rd-message').textContent='Split updated. Review before posting.';
            };
          });
        }
        if(!save.disabled){
          const name=selected().name;
          const readback={
            'te-IN':name+' సరుకులు '+sale.value+' రూపాయలు. పాత బాకీకి '+paid.value+' రూపాయలు. నిర్ధారించండి.',
            'hi-IN':name+' का सामान '+sale.value+' रुपये। पुराने उधार के लिए '+paid.value+' रुपये। पुष्टि करें।',
            'en-IN':name+' spent '+sale.value+' rupees and repaid '+paid.value+' rupees. Please confirm.'
          };
          speak(readback[language()]);
        }
      }catch(e){error(e)}
    };
    save.onclick=async()=>{
      save.disabled=true;
      try{
        const result=await post('/'+r.id+'/post',{customerId:selected().id,balance:selected().balance,sale:sale.value,repaid:paid.value});
        const message=result.name+' now owes '+money(result.balance);
        speak(message);toast(message);refreshAll();await load();
      }catch(e){
        if(e.status===409){toast(e.message,'warn');await load()}
        else{error(e);calculate()}
      }
    };
  }

  function closeBook(values){
    const {credit,repaid}=data.today;
    root.innerHTML=`<button class="rd-link rd-back" id="rd-back">← All receipts</button>
    <div class="rd-card"><div class="rd-cap">DAY CLOSE · IST</div><h2>Do the books match?</h2>
    <p class="rd-help">Enter independent totals for today. Include settled and split payments once, excluding opening cash and pending transfers.</p>
    <button class="rd-link" id="rd-example">Try a sample day with an ₹800 gap</button>
    <label>Sales register, including credit (₹)<input id="rd-register" inputmode="decimal"></label>
    <div class="rd-actions"><label>Digital receipts (₹)<input id="rd-digital" inputmode="decimal"></label><label>Cash collected (₹)<input id="rd-cash" inputmode="decimal"></label></div>
    ${row('Less debt collected','− '+money(repaid))}${row('Plus new credit','+ '+money(credit))}
    <div id="rd-diff" aria-live="polite"></div>
    <p class="rd-help">A gap can mean an unlogged credit sale, missed collection or incorrect register total. Check the source before adding an entry. This check assumes no advances, refunds or other inflows.</p></div>`;
    el('rd-back').onclick=render;
    const fields=['rd-register','rd-digital','rd-cash'].map(el);
    const update=()=>{
      const out=el('rd-diff');out.textContent='';
      if(fields.some(f=>!valid(f.value)))return;
      const [sales,digital,notes]=fields.map(f=>cents(f.value));
      const accounted=digital+notes-cents(repaid)+cents(credit);
      const gap=sales-accounted;
      out.innerHTML=row('Accounted sales',cash(accounted))+row(gap>0?'Unexplained shortfall':gap<0?'Over register':'Books match',cash(Math.abs(gap)));
      if(gap>0){
        const add=document.createElement('button');
        add.className='btn ghost wide';
        add.id='rd-resolve';
        add.textContent='Review a missing credit sale';
        const inputs=fields.map(f=>f.value);
        add.onclick=()=>openManualEntry({amount:gap/100,onSave:async()=>{
          const view=generation;
          try{
            const updated=await api('/api/receipts');
            if(view!==generation)return;
            data=updated;
            closeBook(inputs);
          }catch(e){error(e)}
        }});
        out.append(add);
      }
    };
    el('rd-example').onclick=()=>{
      const digital=Math.max(14200,Number(repaid));
      fields[0].value=(cents(digital)+380000-cents(repaid)+cents(credit)+80000)/100;
      fields[1].value=digital;
      fields[2].value=3800;
      update();
    };
    fields.forEach((f,i)=>{
      f.oninput=update;
      if(Array.isArray(values))f.value=values[i];
    });
    update();
  }
  return {load,clear,
    languageChanged(){
      const field=el('rd-text');
      if(field&&Object.values(samples).includes(field.value)){
        field.value=samples[language()];
        field.dispatchEvent(new Event('input'));
      }
    },
    receive(text){
      if(!receipt||!el('rd-text')||root.hidden)return;
      el('rd-text').value=text;el('rd-parse').click();
    }
  };
}
