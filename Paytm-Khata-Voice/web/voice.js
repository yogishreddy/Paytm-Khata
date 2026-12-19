let socket,ctx,stream,processor,rec,holding=false,playing=[],next=0,heard='',spoken='',timer,ignore=false
let activeTier='fallback',sarvamChunks=[],sarvamAudio=null
function setWave(w){
 const st=$('stage'),lb=$('waveState')
 if(st)st.dataset.wave=w
 if(lb&&typeof tr==='function')lb.textContent=tr('wave'+w[0].toUpperCase()+w.slice(1))
}
function silence(){
 window.speechSynthesis?.cancel()
 if(sarvamAudio){sarvamAudio.pause();sarvamAudio.src='';sarvamAudio=null}
 for(const p of playing)p.stop()
 playing=[];next=0
 if(!holding)setWave('idle')
}
function say(t){
 if(!window.speechSynthesis||holding||!t)return
 silence()
 const u=new SpeechSynthesisUtterance(t)
 u.lang=/[ఀ-౿]/.test(t)?'te-IN':/[ऀ-ॿ]/.test(t)?'hi-IN':'en-IN'
 u.onstart=()=>setWave('speaking')
 u.onend=u.onerror=()=>{if(!holding)setWave('idle')}
 setWave('speaking')
 speechSynthesis.speak(u)
}
function mode(label){
 if(label===true)label='Live'
 if(label===false)label='Fallback'
 const key=label==='Sarvam'?'tierSarvam':label==='Live'?'tierLive':'tierFallback'
 $('mode').textContent=tr(key)
 const online=label==='Live'||label==='Sarvam'
 $('mode').classList.toggle('online',online)
 $('mode').classList.toggle('mode-neutral',!online)
}
function sarvamMode(){
 if(socket){socket.onclose=null;socket.close();socket=null}
 activeTier='sarvam';mode('Sarvam')
}
function failoverFromSarvam(msg){
 activeTier='fallback'
 if(state?.live){
  $('heard').textContent=(msg||'')+' '+tr('switchingToLive')
  live()
 }else{
  mode('Fallback')
  $('heard').textContent=(msg||'')+' '+tr('switchedToFallback')
 }
}
function fallback(){
 clearTimeout(timer)
 if(socket){socket.onclose=null;socket.close();socket=null}
 activeTier='fallback';mode('Fallback')
 if(holding){release();$('heard').textContent=tr('voiceSwitchedFallback')}
}
function live(){
 activeTier='live'
 const ws=new WebSocket((location.protocol==='https:'?'wss':'ws')+'://'+location.host+'/live/'+sid+'?lang='+langCode())
 socket=ws;ws.binaryType='arraybuffer';ws.onclose=fallback
 timer=setTimeout(fallback,11000)
 ws.onmessage=({data})=>{
  if(ws!==socket)return
  if(typeof data!=='string'){
   if(!ctx||holding||ignore)return
   setWave('speaking')
   const pcm=new Int16Array(data),b=ctx.createBuffer(1,pcm.length,24000)
   b.getChannelData(0).set(Float32Array.from(pcm,x=>x/32768))
   const p=ctx.createBufferSource();p.buffer=b;p.connect(ctx.destination)
   next=Math.max(ctx.currentTime,next);p.start(next);next+=b.duration;playing.push(p)
   p.onended=()=>{playing=playing.filter(a=>a!==p);if(!playing.length&&!holding)setWave('idle')}
   return
  }
  const x=JSON.parse(data)
  if(x.ready){clearTimeout(timer);ws.ready=true;activeTier='live';mode('Live')}
  if(x.stop)silence()
  if(x.inputTranscription)$('heard').textContent=heard+=x.inputTranscription
  if(x.result&&x.result.say)show(x.result,false)
  if(x.outputTranscription&&!holding&&!ignore){clearTimeout(timer);$('answer').textContent=spoken+=x.outputTranscription}
  if(x.done&&spoken){clearTimeout(timer);if(!playing.length&&!holding)setWave('idle')}
 }
}
function encodeWav(chunks,sampleRate){
 const total=chunks.reduce((n,c)=>n+c.length,0),buf=new ArrayBuffer(44+total*2),v=new DataView(buf)
 const str=(o,s)=>{for(let i=0;i<s.length;i++)v.setUint8(o+i,s.charCodeAt(i))}
 str(0,'RIFF');v.setUint32(4,36+total*2,true);str(8,'WAVE');str(12,'fmt ')
 v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true)
 v.setUint32(24,sampleRate,true);v.setUint32(28,sampleRate*2,true)
 v.setUint16(32,2,true);v.setUint16(34,16,true);str(36,'data');v.setUint32(40,total*2,true)
 let off=44
 for(const c of chunks)for(let i=0;i<c.length;i++,off+=2)v.setInt16(off,c[i],true)
 return new Blob([buf],{type:'audio/wav'})
}
async function sendSarvamAudio(blob){
 const fd=new FormData();fd.append('audio',blob,'voice.wav');fd.append('lang',$('lang').value)
 const ac=new AbortController(),t=setTimeout(()=>ac.abort(),15000)
 $('heard').textContent=tr('transcribing');setWave('thinking')
 try{
  const r=await fetch('/voice/sarvam/'+sid,{method:'POST',body:fd,signal:ac.signal})
  const x=await r.json()
  if(!r.ok||x.failover)throw Error(x.error||'Sarvam failed')
  if(x.transcript)$('heard').textContent=x.transcript
  if(x.result)await show(x.result,false)
  if(x.usage&&$('spend'))$('spend').textContent='₹'+Number(x.usage.total_spend_inr).toFixed(2)+' · '+x.usage.total_stt_seconds+'s STT · '+x.usage.total_tts_chars+' chars'
  if(x.audio&&!holding){
   silence();sarvamAudio=new Audio('data:'+(x.audio_mime||'audio/mpeg')+';base64,'+x.audio)
   sarvamAudio.onended=sarvamAudio.onerror=()=>{if(!holding)setWave('idle')}
   setWave('speaking')
   sarvamAudio.play().catch(()=>{setWave('idle')})
  }else if(!holding)setWave('idle')
 }catch(e){setWave('idle');failoverFromSarvam(e.name==='AbortError'?'Sarvam timed out.':e.message)}
 finally{clearTimeout(t)}
}
async function press(e){
 if(holding)return
 if(e.pointerId!==undefined)$('mic').setPointerCapture(e.pointerId)
 holding=true;silence();clearTimeout(timer);heard=spoken='';ignore=true;sarvamChunks=[]
 setWave('listening')
 $('mic').classList.add('active');$('hint').textContent=tr('releaseToSend');$('heard').textContent=tr('listening')
 if(activeTier==='sarvam'||socket?.ready){
  try{
   ctx??=new AudioContext({sampleRate:16000});await ctx.resume()
   stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,channelCount:1}})
   if(!holding||(activeTier!=='sarvam'&&!socket?.ready)){stream.getTracks().forEach(t=>t.stop());return}
   const source=ctx.createMediaStreamSource(stream)
   processor=ctx.createScriptProcessor(2048,1,1)
   processor.onaudioprocess=e=>{
    if(!holding)return
    const x=e.inputBuffer.getChannelData(0)
    const pcm=Int16Array.from(x,a=>Math.max(-32768,Math.min(32767,a*32768)))
    if(activeTier==='sarvam')sarvamChunks.push(pcm)
    else if(socket?.ready)socket.send(pcm.buffer)
   }
   if(activeTier==='live')socket.send('start')
   source.connect(processor);processor.connect(ctx.destination)
   return
  }catch{
   if(activeTier==='sarvam')failoverFromSarvam(tr('micError'))
   else{fallback();$('heard').textContent=tr('micError')}
   return
  }
 }
 const R=window.SpeechRecognition||window.webkitSpeechRecognition
 if(!R){release();$('heard').textContent=tr('speechUnavailable');return}
 rec=new R();rec.lang=$('lang').value;rec.interimResults=true;rec.continuous=true
 rec.onresult=e=>{$('heard').textContent=heard=Array.from(e.results,r=>r[0].transcript).join(' ')}
 rec.onerror=()=>{$('heard').textContent=tr('speechUnavailable')}
 rec.onend=()=>{rec=null;release();if(heard)ask(heard)}
 try{rec.start()}catch{rec=null;release();$('heard').textContent=tr('speechUnavailable')}
}
function release(){
 if(!holding)return
 holding=false;ignore=false;$('mic').classList.remove('active');$('hint').textContent=tr('holdToTalk')
 if(processor){
  processor.disconnect();processor=null;stream.getTracks().forEach(t=>t.stop())
  if(activeTier==='sarvam'&&sarvamChunks.length){
   sendSarvamAudio(encodeWav(sarvamChunks,ctx?.sampleRate||16000))
  }else if(socket?.ready){
   setWave('thinking')
   socket.send('end')
   timer=setTimeout(()=>{fallback();setWave('idle');$('heard').textContent=tr('noLiveResponse')},17000)
  }else setWave('idle')
 }else if(rec){setWave('thinking');rec.stop()}
 else{setWave('idle');$('heard').textContent=tr('holdPrompt')}
}
$('mic').onpointerdown=press
$('mic').onpointerup=$('mic').onpointercancel=release
$('mic').oncontextmenu=e=>e.preventDefault()
$('mic').onkeydown=e=>{if(e.key===' '&&!e.repeat)press(e)}
$('mic').onkeyup=release
window.addEventListener('blur',release)
