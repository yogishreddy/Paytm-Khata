"""Run with a 16 kHz mono 16-bit WAV and GEMINI_API_KEY. Uses only an in-memory demo."""
import wave,sys,os,asyncio,threading
os.environ['DB']=':memory:'
import app as server
from app import app
server.db=server.sqlite3.connect(':memory:',check_same_thread=False)
server.db.row_factory=server.sqlite3.Row
server.connect(':memory:').backup(server.db)
server.seed(server.db)
from fastapi.testclient import TestClient

with wave.open(sys.argv[1]) as wav:
    assert (wav.getframerate(),wav.getsampwidth(),wav.getnchannels())==(16000,2,1)
    with TestClient(app).websocket_connect('/live/check') as ws:
        assert ws.receive_json()['ready']
        ws.send_text('start')
        while packet:=wav.readframes(2048):
            ws.send_bytes(packet)
        ws.send_text('end')
        size=0
        for i in range(2000):
            msg=ws.receive()
            if msg.get('bytes'):size+=len(msg['bytes'])
            elif msg.get('text'):
                print(msg['text'][:110],flush=True)
                if 'done' in msg['text'] and size:break
            else:break
        print('PCM bytes',size)
        assert size

