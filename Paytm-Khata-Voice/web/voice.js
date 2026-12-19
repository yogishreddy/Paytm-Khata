let socket,ctx,stream,processor,rec,holding=false,playing=[],next=0,heard='',spoken='',timer,ignore=false
function silence(){
 window.speechSynthesis?.cancel()
 for(const p of playing)p.stop()
 playing=[];next=0
}
function say(t){
 if(!window.speechSynthesis||holding||!t)return
 silence()
 const u=new SpeechSynthesisUtterance(t)
 u.lang=/[ఀ-౿]/.test(t)?'te-IN':/[ऀ-ॿ]/.test(t)?'hi-IN':'en-IN'
 speechSynthesis.speak(u)
}
function mode(on){
 $('mode').textContent='Voice mode: '+(on?'Live':'Fallback')
 $('mode').classList.toggle('online',on)
}
function fallback(){
 clearTimeout(timer)
 if(socket){socket.onclose=null;socket.close();socket=null}
 mode(false)
 if(holding){release();$('heard').textContent='Voice switched to fallback. Hold to try again.'}
}
function live(){
 const ws=new WebSocket((location.protocol==='https:'?'wss':'ws')+'://'+location.host+'/live/'+sid)
 socket=ws;ws.binaryType='arraybuffer';ws.onclose=fallback
 timer=setTimeout(fallback,11000)
 ws.onmessage=({data})=>{
  if(ws!==socket)return
  if(typeof data!=='string'){
   if(!ctx||holding||ignore)return
   const pcm=new Int16Array(data),b=ctx.createBuffer(1,pcm.length,24000)
   b.getChannelData(0).set(Float32Array.from(pcm,x=>x/32768))
   const p=ctx.createBufferSource();p.buffer=b;p.connect(ctx.destination)
   next=Math.max(ctx.currentTime,next);p.start(next);next+=b.duration;playing.push(p)
   p.onended=()=>playing=playing.filter(a=>a!==p)
   return
  }
  const x=JSON.parse(data)
  if(x.ready){clearTimeout(timer);ws.ready=true;mode(true)}
  if(x.stop)silence()
  if(x.inputTranscription)$('heard').textContent=heard+=x.inputTranscription
  if(x.result&&x.result.say)show(x.result,false)
  if(x.outputTranscription&&!holding&&!ignore){clearTimeout(timer);$('answer').textContent=spoken+=x.outputTranscription}
  if(x.done&&spoken)clearTimeout(timer)
 }
}
async function press(e){
 if(holding)return
 if(e.pointerId!==undefined)$('mic').setPointerCapture(e.pointerId)
 holding=true;silence();clearTimeout(timer);heard=spoken='';ignore=true
 $('mic').classList.add('active');$('hint').textContent='Release to send';$('heard').textContent='Listening…'
 if(socket?.ready){
  try{
   ctx??=new AudioContext({sampleRate:16000});await ctx.resume()
   stream=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,channelCount:1}})
   if(!holding||!socket?.ready){stream.getTracks().forEach(t=>t.stop());return}
   const source=ctx.createMediaStreamSource(stream)
   processor=ctx.createScriptProcessor(2048,1,1)
   processor.onaudioprocess=e=>{
    if(!holding||!socket?.ready)return
    const x=e.inputBuffer.getChannelData(0)
    socket.send(Int16Array.from(x,a=>Math.max(-32768,Math.min(32767,a*32768))).buffer)
   }
   socket.send('start');source.connect(processor);processor.connect(ctx.destination)
   return
  }catch{fallback();$('heard').textContent='Check microphone permission or type below.';return}
 }
 const R=window.SpeechRecognition||window.webkitSpeechRecognition
 if(!R){release();$('heard').textContent='Speech unavailable here. Type below.';return}
 rec=new R();rec.lang=$('lang').value;rec.interimResults=true;rec.continuous=true
 rec.onresult=e=>{$('heard').textContent=heard=Array.from(e.results,r=>r[0].transcript).join(' ')}
 rec.onerror=()=>{$('heard').textContent='Speech unavailable. Type below.'}
 rec.onend=()=>{rec=null;release();if(heard)ask(heard)}
 try{rec.start()}catch{rec=null;release();$('heard').textContent='Speech unavailable. Type below.'}
}
function release(){
 if(!holding)return
 holding=false;ignore=false;$('mic').classList.remove('active');$('hint').textContent='Hold to talk'
 if(processor){
  processor.disconnect();processor=null;stream.getTracks().forEach(t=>t.stop())
  if(socket?.ready){
   socket.send('end')
   timer=setTimeout(()=>{fallback();$('heard').textContent='No Live response. Try again or type below.'},17000)
  }
 }else if(rec)rec.stop()
 else $('heard').textContent='Hold while speaking, then release.'
}
$('mic').onpointerdown=press
$('mic').onpointerup=$('mic').onpointercancel=release
$('mic').oncontextmenu=e=>e.preventDefault()
$('mic').onkeydown=e=>{if(e.key===' '&&!e.repeat)press(e)}
$('mic').onkeyup=release
window.addEventListener('blur',release)
