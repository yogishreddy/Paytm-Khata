import asyncio,base64,websockets
from agent import *

URL='wss://generativelanguage.googleapis.com/ws/google.ai.generativelanguage.v1beta.GenerativeService.BidiGenerateContent'
def setup(handle=None,lang='en'):
    return dict(setup=dict(model='models/'+os.getenv('LIVE_MODEL','gemini-live-1'),
        generationConfig=dict(responseModalities=['AUDIO']),
        systemInstruction=dict(parts=[dict(text=SYSTEM+f' Selected shop language: {norm_lang(lang)}. Today: '+date())]),
        tools=[dict(functionDeclarations=TOOLS)],inputAudioTranscription={},outputAudioTranscription={},
        realtimeInputConfig=dict(automaticActivityDetection=dict(disabled=True)),
        sessionResumption=dict(handle=handle) if handle else {}))

def remote():
    return websockets.connect(URL,additional_headers={'x-goog-api-key':KEY},open_timeout=8,close_timeout=1,ping_interval=20,ping_timeout=15)

async def send_ws_json(ws,payload):
    await asyncio.wait_for(ws.send_json(payload),timeout=5)

async def send_ws_bytes(ws,payload):
    await asyncio.wait_for(ws.send_bytes(payload),timeout=5)

async def proxy(ws,s,lang='en'):
    await ws.accept()
    if not KEY: return await ws.close()
    s.lang=norm_lang(lang)
    handle=None
    resumes=0
    async def upstream(g):
        while True:
            msg=await ws.receive()
            if msg['type']=='websocket.disconnect': return
            if msg.get('bytes'):
                data=dict(audio=dict(data=base64.b64encode(msg['bytes']).decode(),mimeType='audio/pcm;rate=16000'))
            elif msg.get('text')=='start':
                s.start(''); data=dict(activityStart={})
            else: data=dict(activityEnd={})
            await asyncio.wait_for(g.send(json.dumps(dict(realtimeInput=data))),timeout=5)
    try:
        while True:
            async with remote() as g:
                await asyncio.wait_for(g.send(json.dumps(setup(handle,s.lang))),timeout=5)
                async def downstream():
                    nonlocal handle
                    try:
                        async for raw in g:
                            x=json.loads(raw)
                            if 'setupComplete' in x: await send_ws_json(ws,dict(ready=True))
                            update=x.get('sessionResumptionUpdate',{})
                            if update.get('resumable'): handle=update.get('newHandle')
                            if 'goAway' in x: return 'resume'
                            content=x.get('serverContent',{})
                            if content.get('interrupted'): await send_ws_json(ws,dict(stop=True))
                            for field in ('inputTranscription','outputTranscription'):
                                t=content.get(field,{}).get('text')
                                if t:
                                    if field=='inputTranscription': s.turn=norm(s.turn+' '+t)
                                    await send_ws_json(ws,{field:t})
                            for part in content.get('modelTurn',{}).get('parts',[]):
                                if 'inlineData' in part: await send_ws_bytes(ws,base64.b64decode(part['inlineData']['data']))
                            if 'toolCall' in x:
                                responses=[]
                                for f in x['toolCall']['functionCalls']:
                                    with s.l.db:
                                        s.l.expire()
                                        r=s.call(f['name'],f.get('args',{}))
                                    await send_ws_json(ws,dict(result=r))
                                    responses.append(dict(id=f['id'],name=f['name'],response=r))
                                await asyncio.wait_for(g.send(json.dumps(dict(toolResponse=dict(functionResponses=responses)))),timeout=5)
                            if content.get('turnComplete'): await send_ws_json(ws,dict(done=True))
                    except websockets.exceptions.ConnectionClosed:
                        if handle: return 'resume'
                        raise
                tasks=[asyncio.create_task(fn) for fn in (upstream(g),downstream())]
                try:
                    done,_=await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
                    res=next(iter(done)).result()
                    if res!='resume': break
                    resumes+=1
                    if resumes>3: break
                finally:
                    for t in tasks: t.cancel()
                    await asyncio.gather(*tasks,return_exceptions=True)
    except Exception as exc:
        print('Voice fallback:',type(exc).__name__)
    finally:
        try: await ws.close()
        except RuntimeError: pass
