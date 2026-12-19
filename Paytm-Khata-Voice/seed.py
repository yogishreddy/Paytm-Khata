from ledger import *
import subprocess,tempfile,shutil,pathlib,sys

def seed(db):
    db.execute("INSERT OR IGNORE INTO shop_profiles VALUES('sri-lakshmi-stores','Sri Lakshmi Stores','Neighborhood kirana & daily essentials with voice-verified khata.','Sarjapur Main Road, Bellandur, Bengaluru','9800000001',1)")
    if db.execute('SELECT 1 FROM shop').fetchone(): return
    db.execute("INSERT INTO shop(name) VALUES('Sri Lakshmi Stores')")
    l=Ledger(db)
    for i,name in enumerate(['Ramesh Kumar','Ramesh Rao','Priya Sharma','Suresh Gupta','Anita Devi','Ravi Teja','Lakshmi Das','Meena Patel','Arjun Singh','Farah Khan','Kiran Reddy','Neha Jain'],1):
        db.execute('INSERT INTO customers VALUES(?,?,?,?,?,?)',(i,name,['en','te','hi'][(i-1)%3],str(9000000000+i) if i<12 else None,int(i<12),time.time()-90*DAY if i<12 else None))
        if i<12: l.event('owner','CONSENT',i,ts=time.time()-90*DAY)
    for day in reversed(range(90)):
        for i in range(1,12):
            slot=(day+i-1)%15
            t=time.time()-day*DAY-i*60
            if slot not in (0,5): continue
            n=(200+50*i+50*((day+i-1)//15%4))*100
            if slot==5:
                eid=l.insert(i,'credit',n,t,PENDING)
                state='DISPUTED' if i==6 and day==15 else 'UNCONFIRMED' if day<25 and i in (1,5,8) else 'CONFIRMED'
                l.event('system' if state=='UNCONFIRMED' else 'customer',state,i,eid,'{"their_amount":"₹400"}' if state=='DISPUTED' else '',t+30)
            elif day<84 and (i!=4 or day==42) and (day>10 or i==3):
                l.insert(i,'payment',n if i in (3,7) else n//2,t,'VERIFIED_BY_PAYMENT',actor='system')
    db.commit()

def snapshot(db,shop_id,source_dir=None):
    if not source_dir: raise ValueError('Provide a PGlite snapshot directory.')
    if db.execute('SELECT 1 FROM shop').fetchone(): raise ValueError('Use an empty DB.')
    with tempfile.TemporaryDirectory() as tmp:
        folder=shutil.copytree(source_dir,pathlib.Path(tmp)/'copy',ignore=shutil.ignore_patterns('postmaster.pid'))
        script="""const {PGlite}=require('@electric-sql/pglite');
        (async()=>{const db=new PGlite(process.argv[1]),id=Number(process.argv[2])
        const rows=async q=>(await db.query(q,[id])).rows
        console.log(JSON.stringify([await rows('select name from shops where id=$1'),
        await rows('select id,name from customers where shop_id=$1'),
        await rows('select *,extract(epoch from created_at) as ts,extract(epoch from voided_at) as vt from transactions where shop_id=$1 order by id')]))
        await db.close()})()"""
        shops,customers,entries=json.loads(subprocess.check_output(['node','-e',script,str(folder.resolve()),str(shop_id)]))
    if not shops: raise ValueError('No such shop.')
    db.execute('INSERT INTO shop(name) VALUES(?)',(shops[0]['name'],))
    l=Ledger(db)
    for c in customers: db.execute("INSERT INTO customers(id,name,lang) VALUES(?,?,'en')",(c['id'],c['name']))
    for x in entries:
        cid=x['customer_id']
        eid=l.insert(cid,x['type'],cents(x['amount']),float(x['ts']),'VERIFIED_BY_PAYMENT' if x.get('receipt_id') and x['type']=='payment' else 'UNCONFIRMED',actor='system')
        l.event('system','IMPORTED',cid,detail=f"Source #{x['id']} → #{eid}",ts=float(x['ts']))
        if x['voided']: l.event('system','VOID',cid,eid,ts=float(x['vt'] or x['ts']))
    db.commit()
    print(len(customers),'customers,',len(entries),'entries imported')

if __name__=='__main__':
    db=connect(os.getenv('DB','khata.db'))
    if len(sys.argv)>2: snapshot(db,int(sys.argv[1]),sys.argv[2])
    else: seed(db)





