'use strict';
// One transient SQLite connection for Render's small free instance only.
// Adapt the ledger's fixed SQL statements. All user values remain bound.
const { DatabaseSync } = require('node:sqlite');
const conn = new DatabaseSync(':memory:');
conn.exec('PRAGMA foreign_keys=ON; PRAGMA max_page_count=16384;');

function sqlite(sql) {
  return sql
    .replace(/SERIAL PRIMARY KEY/g,'INTEGER PRIMARY KEY AUTOINCREMENT')
    .replace(/DEFAULT now\(\)/g,'DEFAULT CURRENT_TIMESTAMP')
    .replace(/ALTER TABLE transactions ADD COLUMN receipt_id[\s\S]*?CREATE UNIQUE INDEX one_active_split/,
      'ALTER TABLE transactions ADD COLUMN receipt_id INTEGER REFERENCES receipts(id);\n'+
      'ALTER TABLE transactions ADD COLUMN sale_amount NUMERIC CHECK(sale_amount>=0);\n'+
      'CREATE UNIQUE INDEX one_active_split')
    .replace(/current_date - \(\$2::int - 1\) \* interval '1 day'/g,"date('now', (1-$2)||' days')")
    .replace(/now\(\) - interval '([^']+)'/g,"datetime('now','-$1')")
    .replace(/\((created_at|now\(\)) AT TIME ZONE 'Asia\/Kolkata'\)::date/g,"date($1,'+330 minutes')")
    .replace(/created_at::date/g,'date(created_at)')
    .replace(/now\(\)/g,'CURRENT_TIMESTAMP')
    .replace(/::(float8|int)| FOR UPDATE/g,'');
}

function query(sql, params) {
  const statement = sqlite(sql);
  if (!params && statement.includes(';')) {
    conn.exec(statement);
    return {rows:[],rowCount:0};
  }
  const args = [];
  const prepared = conn.prepare(statement.replace(/\$(\d+)/g, (_,i)=>{
    const value=params[i-1];
    args.push(typeof value==='boolean'?Number(value):value??null);
    return '?';
  }));
  const rows = prepared.all(...args);
  for(const row of rows){
    for(const key of ['voided','reminder_consent'])if(key in row)row[key]=!!row[key];
    for(const key of ['balance','due','sales','credit','repaid','payment_today','credit_today'])
      if(key in row)row[key]=Math.round(row[key]*100)/100;
    if(row.created_at)row.created_at=row.created_at.replace(' ','T')+'Z';
  }
  return {rows,rowCount:rows.length};
}

// Never interleave other requests with an async ledger transaction.
let tail=Promise.resolve();
function enqueue(fn){
  const result=tail.then(fn);
  tail=result.catch(()=>{});
  return result;
}
module.exports={
  query:(sql,params)=>enqueue(()=>query(sql,params)),
  transaction:fn=>enqueue(async()=>{
    conn.exec('BEGIN IMMEDIATE');
    try{
      const result=await fn({query});
      conn.exec('COMMIT');
      return result;
    }catch(err){
      conn.exec('ROLLBACK');
      throw err;
    }
  }),
  end:()=>enqueue(()=>conn.close())
};
