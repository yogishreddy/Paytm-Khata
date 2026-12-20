// Needs Playwright (`npm i -D playwright`) and Chrome. Set PYTHON to pick the interpreter.
const loadPw=()=>{for(const m of ['playwright','../BoliLedger/api/node_modules/playwright']){try{return require(m)}catch{}}throw new Error('Playwright not found: run npm i -D playwright')}
const {chromium}=loadPw(), assert=require('node:assert/strict')
const server=require('child_process').spawn(process.env.PYTHON||'python',['-m','uvicorn','app:app','--port','8196','--no-access-log'],{env:{...process.env,DB:':memory:',GEMINI_API_KEY:''},stdio:'inherit',windowsHide:true})
;(async()=>{
const b=await chromium.launch({channel:'chrome',args:['--mute-audio']})
try{
const p=await b.newPage({viewport:{width:1360,height:960}})
p.setDefaultTimeout(6500)
p.on('pageerror',e=>console.log(e.message))
await p.waitForTimeout(1200)
for(let i=0;i<30;i++){try{await p.goto('http://127.0.0.1:8196');break}catch{await p.waitForTimeout(500)}}
const en=p.getByRole('button',{name:'English',exact:true})
if(await en.isVisible({timeout:3000}).catch(()=>false))await en.click()
await p.waitForSelector('#rows article')
await p.screenshot({path:'owner.png',fullPage:true})
await p.setViewportSize({width:390,height:844})
await p.screenshot({path:'mobile.png',fullPage:true})
assert(await p.evaluate(()=>document.documentElement.scrollWidth<=390))
const ask=async q=>{await p.fill('#q',q);await p.press('#q','Enter')}
await ask('Ramesh took 350 on credit')
await p.click('#extra button:first-child')
await p.click('#save')
const link=async()=>{
 await p.waitForSelector('.message a[href^="/c/"]')
 const c=await b.newPage({viewport:{width:375,height:740}})
 await c.goto(await p.locator('.message a[href^="/c/"]').first().evaluate(a=>a.href));await c.waitForSelector('#yes')
 return c
}
const c=await link()
await c.fill('#amount','300');await c.click('#no')
await p.waitForSelector('.Disputed.badge')
await ask('correct Ramesh Kumar to 300')
await p.click('#save')
const d=await link()
assert.equal(await d.innerText('#sum'),'₹300')
await d.click('#yes')
await p.waitForSelector('#rows article:first-child .Confirmed')
await p.click('#pay');await p.fill('#amt','100');await p.click('#amountForm button')
await p.waitForSelector('#rows article:first-child .Verified')
await ask('delete records')
await p.waitForSelector('#answer:text("only manage")')
await p.click('#log');await p.waitForSelector('#panel :text("BLOCKED")')
console.log('Browser flow passed')
}finally{await b.close()}
})().catch(e=>{console.error(e);process.exitCode=1}).finally(()=>server.kill())
