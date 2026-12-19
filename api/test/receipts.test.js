'use strict';
process.env.BOLI_LOCAL='test';
process.env.EXPOSE_OTP='true';
process.env.LOG_LEVEL='silent';
const assert=require('node:assert/strict');
const request=require('supertest');
const db=require('../src/db');
const app=require('../src/app').createApp();
const {seedDemo}=require('../src/seed');
const cfg=require('../src/config');
const {interpretSplit}=require('../src/split');

async function login(phone){
  const otp=await request(app).post('/api/auth/request-otp').send({phone});
  const login=await request(app).post('/api/auth/verify-otp').send({phone,code:otp.body.devCode});
  return req=>req.set('Authorization','Bearer '+login.body.token);
}
async function run(){
  await db.runMigrations();
  await seedDemo();
  const auth=await login(cfg.demoPhone);
  const get=async()=> (await auth(request(app).get('/api/receipts')).expect(200)).body;
  const {receipts,customers}=await get();
  const id=receipts.find(r=>r.reference==='QR-1042').id;
  const endpoint='/api/receipts/'+id;
  const ravi=customers.find(c=>c.name==='Ravi');
  const draft={customerId:ravi.id,balance:1500,sale:300,repaid:700};
  for(const text of ['రవి మూడు వందలు సరుకులకు, ఏడు వందలు పాత బాకీకి','रवि तीन सौ सामान, सात सौ पुराना उधार','రవి ౭౦౦ పాత బాకీ','रवि ३०० सामान','Ravi 700 repayment and 300 shopping','Ravi moodu vandalu sarukulu','Ravi groceries 300 old balance 700','Ravi paid 1000, 300 for groceries, rest old balance','Ravi ne ek hazaar diye, teen sau aaj ka samaan, baaki udhaar','Ravi 700 old balance','Ravi three hundred for groceries']){
    const split=interpretSplit(text,customers,100000);
    assert.equal(split.sale,300,text);
    assert.equal(split.customerId,ravi.id);
  }
  assert.equal(interpretSplit('Ravi 300',customers,100000).sale,undefined);
  assert.equal(interpretSplit('Ravi or Sita 300 groceries',customers,100000).customerId,null);
  assert.equal(interpretSplit('Ravi 300',customers,100000).clarify,300);
  for(const text of ['Ravi 300 groceries 600 old dues','Ravi 300 sale 700 groceries','రవి 300 కాదు','रवि 300 नहीं']){
    assert.equal(interpretSplit(text,customers,100000).sale,undefined,text);
  }
  const attempt=(d,path=endpoint)=>auth(request(app).post(path+'/post')).send(d);
  await attempt({...draft,sale:301}).expect(400);
  await attempt({...draft,balance:99}).expect(409);
  await attempt({...draft,customerId:customers.find(c=>c.name==='Sita').id,balance:300}).expect(409);
  await attempt(draft,'/api/receipts/'+receipts.find(r=>r.status==='PENDING').id).expect(409);
  const other=await login('9876543210');
  await other(request(app).post(endpoint+'/post')).send(draft).expect(404);
  const both=await Promise.all([attempt(draft),attempt(draft)]);
  assert.deepEqual(both.map(x=>x.status).sort(),[201,409]);
  const saved=both.find(x=>x.status===201).body;
  assert.equal(saved.balance,800);
  assert.equal(Number((await get()).today.sales),300);
  await auth(request(app).delete('/api/transactions/'+saved.id)).expect(200);
  assert.equal(Number((await get()).today.sales),0);
  assert.equal((await get()).customers.find(c=>c.name==='Ravi').balance,1500);
  await attempt({...draft,sale:350.25,repaid:649.75}).expect(201);
  await auth(request(app).post('/api/receipts')).send({reference:'qr-1042',amount:1000}).expect(409);
  console.log('PASS split interpretation, balances, tenant isolation, concurrent posting, reversal and correction');
}
run().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>db.close());
