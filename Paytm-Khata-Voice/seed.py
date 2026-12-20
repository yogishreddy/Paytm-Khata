from ledger import *
import subprocess,tempfile,shutil,pathlib,sys

def reset_db(db):
    if getattr(db, 'is_postgres', False):
        db.executescript("""
        DROP VIEW IF EXISTS book;
        DROP TABLE IF EXISTS messages, audit, transactions, customers, shop, shop_profiles, sessions, join_requests, agent_actions, agent_runs CASCADE;
        """)
        from db_compat import init_postgres_schema
        init_postgres_schema(db)
    else:
        for t in ('messages', 'audit', 'transactions', 'customers', 'shop', 'shop_profiles', 'sessions'):
            db.execute(f"DROP TRIGGER IF EXISTS {t}_UPDATE")
            db.execute(f"DROP TRIGGER IF EXISTS {t}_DELETE")
            db.execute(f"DROP TABLE IF EXISTS {t}")
        db.execute("DROP VIEW IF EXISTS book")
        db.commit()
        db.close()
        raise SystemExit("Please re-connect SQLite after reset_db")


def seed(db, reset=False):
    if reset:
        if getattr(db, 'is_postgres', False):
            reset_db(db)
        else:
            db.executescript("""
            DROP TRIGGER IF EXISTS transactions_UPDATE; DROP TRIGGER IF EXISTS transactions_DELETE;
            DROP TRIGGER IF EXISTS audit_UPDATE; DROP TRIGGER IF EXISTS audit_DELETE;
            DROP TRIGGER IF EXISTS messages_UPDATE; DROP TRIGGER IF EXISTS messages_DELETE;
            DROP VIEW IF EXISTS book;
            DROP TABLE IF EXISTS messages; DROP TABLE IF EXISTS audit; DROP TABLE IF EXISTS transactions;
            DROP TABLE IF EXISTS customers; DROP TABLE IF EXISTS shop; DROP TABLE IF EXISTS shop_profiles; DROP TABLE IF EXISTS sessions; DROP TABLE IF EXISTS join_requests; DROP TABLE IF EXISTS agent_actions; DROP TABLE IF EXISTS agent_runs;
            """)
            db.executescript("""
            CREATE TABLE IF NOT EXISTS shop(name, cash DEFAULT 1);
            CREATE TABLE IF NOT EXISTS shop_profiles(slug PRIMARY KEY, display_name, description, address, public_phone, published DEFAULT 1);
            CREATE TABLE IF NOT EXISTS customers(id INTEGER PRIMARY KEY,name,lang,phone,consent DEFAULT 0,consent_at);
            CREATE TABLE IF NOT EXISTS transactions(id INTEGER PRIMARY KEY,customer_id,type,amount,created_at,previous,version);
            CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY,ts,actor,event,customer_id,entry_id,detail);
            CREATE INDEX IF NOT EXISTS history ON audit(entry_id,id);
            CREATE TABLE IF NOT EXISTS messages(token PRIMARY KEY,entry_id,customer_id,sent,body);
            CREATE TABLE IF NOT EXISTS sessions(sid TEXT PRIMARY KEY, state_json TEXT, updated_at REAL);
            CREATE VIEW IF NOT EXISTS book AS SELECT t.*,a.event status,a.detail FROM transactions t
              JOIN audit a ON a.id=(SELECT max(id) FROM audit WHERE entry_id=t.id AND event NOT IN ('SENT','RATE_LIMIT','RESENT_REQUEST'));
            """)
            for table in ['transactions','audit','messages']:
                for op in ['UPDATE','DELETE']:
                    db.execute(f"CREATE TRIGGER IF NOT EXISTS {table}_{op} BEFORE {op} ON {table} BEGIN SELECT RAISE(ABORT,'immutable'); END")
    db.execute(Ledger.JOIN_TABLE)
    from copilot import ACTIONS_TABLE, RUNS_TABLE
    db.execute(ACTIONS_TABLE); db.execute(RUNS_TABLE)
    if not db.execute("SELECT 1 FROM shop_profiles WHERE slug='sri-lakshmi-stores'").fetchone():
        db.execute("INSERT INTO shop_profiles VALUES('sri-lakshmi-stores','Sri Lakshmi Stores','Neighborhood kirana & daily essentials with voice-verified khata.','Sarjapur Main Road, Bellandur, Bengaluru','9800000001',1)")
    if db.execute('SELECT 1 FROM shop').fetchone(): return
    db.execute("INSERT INTO shop(name) VALUES('Sri Lakshmi Stores')")
    l=Ledger(db)
    for i,name in enumerate(['Ramesh Kumar','Ramesh Rao','Priya Sharma','Suresh Gupta','Anita Devi','Ravi Teja','Lakshmi Das','Meena Patel','Arjun Singh','Farah Khan','Kiran Reddy','Neha Jain'],1):
        db.execute('INSERT INTO customers(id,name,lang,phone,consent,consent_at) VALUES(?,?,?,?,?,?)',(i,name,['en','te','hi'][(i-1)%3],str(9000000000+i) if i<12 else None,int(i<12),time.time()-90*DAY if i<12 else None))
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
                # Realistic mix: most pay in full, two pay part, two fall behind.
                share={1:.75,8:.75,4:.5,9:.5}.get(i,1.0)
                l.insert(i,'payment',int(n*share),t,'VERIFIED_BY_PAYMENT',actor='system')
    if getattr(db, 'is_postgres', False):
        db.execute("SELECT setval(pg_get_serial_sequence('customers','id'), COALESCE((SELECT MAX(id) FROM customers), 1))")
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
    from sarvam_voice import load_dotenv
    load_dotenv()
    db=connect()
    if '--reset' in sys.argv:
        seed(db, reset=True)
        print('Database reset and seeded.')
    elif len(sys.argv)>2: snapshot(db,int(sys.argv[1]),sys.argv[2])
    else: seed(db)





