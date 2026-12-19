'use strict';
const { extractNumberWords } = require('./nlu');

function paise(value) {
  if (!['string','number'].includes(typeof value) || !/^\d{1,10}(?:\.\d{1,2})?$/.test(String(value))) return null;
  return Math.round(Number(value)*100);
}

// Small nearest-neighbour text classifier. Match the clause describing the
// specified portion, never the payment amount inferred from the transcript.
const examples = {
  sale: ['sale','आज की खरीदारी','सामान','आज का बिल','ఈ రోజు','సరుకులకి','సరుకులకు','కొత్త బిల్లు','కొత్త సరుకులు','sarukulu','groceries','today','today sale','today purchase','new purchase','new bill','items','goods','shopping','samaan','aaj ka','saman','ivala','saruku','आज का सामान','आज','సరుకులు','ఈరోజు'],
  repaid: ['old dues','पुराना बकाया','पुराने उधार','बकाया','कर्ज','పాత అప్పు','బాకీ','పాత బాకీకి','paata baki','old balance','old account','previous dues','repayment','debt','old credit','old bill','khata','udhaar','udhar','purana hisaab','purane','bakaya','paatha appu','baki','पुराना उधार','उधार','పాత బాకీ','అప్పు']
};
function features(text) {
  return new Set(text.toLowerCase().split(/\s+/).flatMap(word=>{
    const w=' '+word+' ';
    return Array.from({length:w.length-2},(_,i)=>w.slice(i,i+3));
  }));
}
const bank=Object.entries(examples).flatMap(([label,phrases])=>phrases.map(s=>({label,v:features(s)})));
function classify(text) {
  const f=features(text);
  const scores={sale:0,repaid:0};
  for(const {label,v} of bank){
    const overlap=[...v].filter(k=>f.has(k)).length;
    scores[label]=Math.max(scores[label],overlap/Math.sqrt(v.size*f.size||1));
  }
  if(Math.max(...Object.values(scores))<0.31 || Math.abs(scores.sale-scores.repaid)<0.09)return null;
  return scores.sale>scores.repaid?'sale':'repaid';
}

// Match across scripts only when exactly one shop record fits.
const names=new Map();
for(const group of ['ravi रवि రవి','sita सीता సీత','ramesh रमेश రమేష్','anil अनिल అనిల్','lakshmi लक्ष्मी లక్ష్మి','venkat वेंकट వెంకట్']){
  for(const name of group.split(' '))names.set(name,group.split(' ')[0]);
}
const numbers=new Map();
for(const group of ['one एक ఒక','two दो రెండు','three तीन మూడు','four चार నాలుగు','five पांच पाँच ఐదు','six छह ఆరు','seven सात ఏడు','eight आठ ఎనిమిది','nine नौ తొమ్మిది','hundred सौ వందలు వందల','thousand हजार हज़ार వెయ్యి వేలు','fifty पचास యాభై']){
  for(const word of group.split(' '))numbers.set(word,group.split(' ')[0]);
}
const words=/[\p{L}\p{M}]+/gu;
function interpretSplit(raw,customers,total){
  let text=raw.toLowerCase().replace(/[०-९]/g,d=>d.charCodeAt(0)-2406)
    .replace(/[౦-౯]/g,d=>d.charCodeAt(0)-3174).replace(/(\d),(?=\d{3}\b)/g,'$1')
    .replace(/[₹!?]/g,' ').replace(/\.(?!\d)/g,' ').replace(/\s+/g,' ').trim();
  const clean=s=>' '+s.replace(words,w=>names.get(w)||w).replace(/[^\p{L}\p{M}\d]+/gu,' ').trim()+' ';
  const matches=customers.filter(c=>clean(text).includes(clean(c.name.toLowerCase())));
  const customerId=matches.length===1?matches[0].id:null;
  const unsure=message=>({customerId,message});
  if(/नहीं|गलत|కాదు|వద్దు|తప్పు|[-−]\s*\d|\b(not|cancel|instead|sorry|wrong|nahi|kaadu|minus)\b/.test(text))return unsure('Please enter the corrected split below.');
  // Number words are parsed independently for each uninterrupted phrase.
  text=text.replace(words,w=>numbers.get(w)||w);
  text=text.replace(/(?:\b(?:okati|rendu|moodu|nalugu|aidu|aaru|edu|enimidi|tommidi|vandalu|vandala|veyyi|do|char|chhe|nau|pachas|one|two|three|four|five|six|seven|eight|nine|ten|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|thousand|ek|teen|chaar|paanch|saat|aath|sau|hazar|hazaar)\b\s*)+/g,
    phrase=>String(extractNumberWords(phrase.trim().replace('hazaar','hazar'))||phrase)+' ');
  const nums=[...text.matchAll(/\d+(?:\.\d+)?/g)];
  if(nums.length>1 && paise(nums[0][0])===total)nums.shift();
  if(!nums.length||nums.length>2)return unsure('Give one portion or both amounts with their labels.');
  const parts=nums.map(n=>paise(n[0]));
  if(parts.some(n=>!n||n>total))return unsure('That amount does not fit the selected receipt.');
  const separator=/[,;।]|\b(?:and|rest|baaki|remaining|balance goes|aur|migatha)\b|बाकी|और|మిగతా|మరియు/;
  const hit=nums[0], part=parts[0];
  const before=text.slice(0,hit.index).split(/[,;]|\d+/).pop();
  const after=text.slice(hit.index+hit[0].length,nums[1]?.index);
  const middle=after.split(separator);
  if(nums.length===2){
    if(part+parts[1]!==total)return unsure('Both amounts must add up to the receipt. Check the numbers.');
    const end=text.slice(nums[1].index+nums[1][0].length);
    const prefix=middle.length===1&&!classify(end)&&classify(before);
    const left=prefix||classify(middle[0])||classify(before);
    const right=classify(end)||classify(middle.length>1?middle.at(-1):prefix?after:'');
    if(!left||!right||left===right)return unsure('Label one amount as a sale and the other as old dues.');
    const sale=left==='sale'?part:parts[1];
    return {customerId,sale:sale/100,repaid:(total-sale)/100,message:'Both portions match the receipt. Check the customer and split.'};
  }
  const label=classify(middle[0])||classify(before);
  if(!label)return {...unsure('What was ₹'+part/100+' for?'),clarify:part/100};
  const sale=label==='sale'?part:total-part;
  return {customerId,sale:sale/100,repaid:(total-sale)/100,
    message:(customerId?'':'Choose the customer. ')+'Interpreted ₹'+(part/100)+' as '+(label==='sale'?'today’s sale.':'old dues.')};
}
module.exports={interpretSplit,paise};
