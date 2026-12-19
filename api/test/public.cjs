const assert = require('node:assert/strict');
const {chromium} = require('playwright');
const child = process.argv[2] ? null : require('child_process').spawn(process.execPath,[require.resolve('../public.js')],{env:{...process.env,PORT:'4198'},stdio:'inherit'});
const base = process.argv[2] || 'http://127.0.0.1:4198';
(async()=>{
  let browser;
  try{
    for(let i=0;i<60;i++){
      const ready=await fetch(base+'/api/ready',{signal:AbortSignal.timeout(5000)}).catch(()=>null);
      if(ready?.ok)break;
      await new Promise(resolve=>setTimeout(resolve,500));
    }
    assert.equal((await fetch(base+'/api/auth/request-otp',{method:'POST'})).status,404);
    browser=await chromium.launch({channel:'chrome'});
    for(const first of [true,false]){
      const page=await browser.newPage({viewport:{width:390,height:844}});
      page.on('response',res=>{if(res.status()>=500)throw Error(res.url())});
      await page.goto(base,{waitUntil:'domcontentloaded'});
      assert(await page.isHidden('#step-phone'));
      await page.click('#demo-login');
      await page.getByText('QR-1042',{exact:true}).click();
      await page.click('#rd-parse');
      await page.waitForSelector('#rd-post:enabled');
      assert.match(await page.innerText('#rd-calc'),/₹800/);
      if(first){
        await page.click('#rd-post');
        await page.getByText('Ravi · Posted').waitFor();
      }
      await page.close();
    }
    console.log('PASS public demo, disabled OTP, receipt posting and isolated second guest');
  } finally {if(browser)await browser.close();child?.kill()}
})().catch(e=>{console.error(e);process.exitCode=1});
