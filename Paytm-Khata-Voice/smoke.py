from live import *
from seed import seed
async def test():
    db=connect(':memory:'); seed(db)
    s=Session(Ledger(db)); s.start('')
    print(await s.ask('What does Ramesh Kumar owe me?'))
    async with remote() as g:
        await g.send(json.dumps(setup()))
        print(list(json.loads(await g.recv())))
        await g.send(json.dumps(dict(realtimeInput=dict(text='What does Priya owe me?'))))
        size=0
        async for raw in g:
            x=json.loads(raw)
            for f in x.get('toolCall',{}).get('functionCalls',[]):
                print(f)
                r=s.call(f['name'],f.get('args',{}))
                await g.send(json.dumps(dict(toolResponse=dict(functionResponses=[dict(id=f['id'],name=f['name'],response=r)]))))
            c=x.get('serverContent',{})
            for p in c.get('modelTurn',{}).get('parts',[]):size+=len(p.get('inlineData',{}).get('data',''))
            if 'outputTranscription' in c:print(c['outputTranscription']['text'],end='')
            if c.get('turnComplete') and size:print('audio base64 length',size);break
asyncio.run(asyncio.wait_for(test(),35))

