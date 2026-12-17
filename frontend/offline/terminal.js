'use strict';
const $ = s => document.querySelector(s);
const query = new URLSearchParams(location.search);
const camera = query.get('camera');
if(query.get('from')==='cams'){
 $('#back').href='/console/?tab=cams';
 $('#back').textContent='← Камери';
}else if(query.get('monitor')){
 $('#back').href='/console/?tab=points&monitor='+encodeURIComponent(query.get('monitor'));
 $('#back').textContent='← До перегляду';
}
$('#signin').href=$('#back').href;
const canvas = $('canvas'), ctx = canvas.getContext('2d');
const icons = {
 ready:'M8 3H3v5m13-5h5v5M3 16v5h5m8 0h5v-5M12 9v6M9 12h6',
 ok:'M12 22V3M3 12l9-9 9 9',no:'M4 4l16 16M20 4L4 20',
 wait:'M12 2v13m0 3v4'
};
const states = {
 FACE_CENTER:['ready','Погляньте прямо','Тримайте обличчя в рамці'],
 FACE_TURN:['ready','Поверніть голову','Трохи поверніть голову в будь-який бік'],
 FACE_RETURN:['ready','Погляньте прямо','Поверніться у вихідне положення'],
 TURNSTILE_READY:['ready','Погляньте в камеру','Розташуйте обличчя в рамці'],
 VERIFYING:['ready','Перевіряємо…','Затримайте погляд на камері'],
 CHECKING_QUALITY:['wait','Погляньте прямо','Підійдіть ближче, тримайте голову рівно'],
 MULTIPLE:['wait','По одній людині','У кадрі має бути одне обличчя'],
 ACCESS_GRANTED:['ok','Проходьте',''],
 ACCESS_DENIED:['no','Прохід закрито','Зверніться до адміністратора'],
 NOT_RECOGNIZED:['no','Спробуйте ще раз','Погляньте прямо або скористайтеся карткою'],
 LIVENESS_FAILED:['no','Перевірку не пройдено','Спробуйте ще раз або скористайтеся карткою'],
 CLEAR:['ready','Звільніть прохід','Відійдіть від камери'],
 TURNSTILE_PAUSED:['wait','Прохід призупинено','Зверніться до оператора'],
 OFFLINE:['wait','Немає відео','Відновлюємо з’єднання…'],
 LOGIN:['wait','Потрібен вхід','Після входу поверніться на цей екран'],
 ERROR:['wait','Перевірка недоступна','Зверніться до оператора']
};
states.VERIFICATION_FAILED=states.LIVENESS_FAILED;
let audio, previous='', lastTone=-Infinity, lastFrame=0;
$('#sound').onclick=async()=>{
 if(!audio) audio=new AudioContext();
 const enable=$('#sound').getAttribute('aria-pressed')!=='true';
 if(enable) await audio.resume(); else await audio.suspend();
 $('#sound').setAttribute('aria-pressed',String(enable));
 $('#waves').setAttribute('d',enable?'M16 8q4 4 0 8m3-11q7 7 0 14':'M16 9l6 6m0-6-6 6');
};
$('#full').onclick=()=>document.fullscreenElement?document.exitFullscreen():document.documentElement.requestFullscreen();
document.addEventListener('fullscreenchange',()=>{
 const label=document.fullscreenElement?'Згорнути':'На весь екран';
 $('#full span').textContent=label;
 $('#full').title=label;
 $('#full').setAttribute('aria-label',label);
});
function tone(ok){
 if(audio?.state!=='running'||performance.now()-lastTone<1300)return;
 lastTone=performance.now();
 (ok?[660,880]:[330,220]).forEach((hz,i)=>{
  const osc=audio.createOscillator(),gain=audio.createGain(),t=audio.currentTime+i*.15;
  osc.frequency.value=hz; gain.gain.setValueAtTime(.001,t);
  gain.gain.exponentialRampToValueAtTime(.1,t+.02);
  gain.gain.exponentialRampToValueAtTime(.001,t+.19);
  osc.connect(gain).connect(audio.destination);osc.start(t);osc.stop(t+.2);
 });
}
function show(key){
 if(previous===key)return;
 const [kind,title,tip]=states[key]||states.ERROR;
 if((kind==='ok'||kind==='no')&&document.body.dataset.tone!==kind)tone(kind==='ok');
 previous=key;document.body.dataset.tone=kind;
 $('#mark').setAttribute('d',icons[kind]);$('h1').textContent=title;$('p').textContent=tip;
 $('#signin').hidden=key!=='LOGIN';
}
function draw(img,box){
 const w=canvas.width=canvas.clientWidth,h=canvas.height=canvas.clientHeight;
 const scale=Math.max(w/img.width,h/img.height);
 const [x,y,bw,bh]=box||[0,0,img.width,img.height];
 const dx=Math.max(w-img.width*scale,Math.min(0,w/2-(x+bw/2)*scale));
 const dy=Math.max(h-img.height*scale,Math.min(0,h/2-(y+bh/2)*scale));
 ctx.drawImage(img,dx,dy,img.width*scale,img.height*scale);
 const width=box?bw*scale:Math.min(w*.58,h*.54),height=box?bh*scale:width*1.28;
 const left=box?dx+x*scale:(w-width)/2,top=box?dy+y*scale:(h-height)/2;
 if(document.body.dataset.tone==='ok'||previous==='ACCESS_DENIED')return;
 ctx.lineCap='square';
 const l=Math.min(width,height)*.14;
 for(const a of [0,1])for(const b of [0,1]){
  const u=left+a*width,v=top+b*height;
  ctx.beginPath();ctx.moveTo(u+(1-2*a)*l,v);ctx.lineTo(u,v);ctx.lineTo(u,v+(1-2*b)*l);
  ctx.strokeStyle='#0009';ctx.lineWidth=5;ctx.stroke();
  ctx.strokeStyle='white';ctx.lineWidth=3;ctx.stroke();
 }
}
function clearView(key){ctx.clearRect(0,0,canvas.width,canvas.height);show(key)}
async function refresh(){
 let delay=95;
 try{
  if(!camera){clearView('ERROR');return}
  const start=performance.now();
  const r=await fetch('/api/cameras/'+encodeURIComponent(camera)+'/terminal',{cache:'no-store',signal:AbortSignal.timeout(1500)});
  if(!r.ok){clearView(r.status===401?'LOGIN':r.status===404?'ERROR':'OFFLINE');delay=1000;return}
  const img=await createImageBitmap(await r.blob());
  try{
   if(performance.now()-start>1000)throw Error();
   $('#name').textContent=decodeURIComponent(r.headers.get('X-Lane-Name'));
   $('#mode').textContent=r.headers.get('X-Lane-Mode')==='demo'?'Демонстраційний режим':'Віртуальний замок';
   show(r.headers.get('X-Lane-State'));draw(img,JSON.parse(r.headers.get('X-Lane-Box')));
   lastFrame=performance.now();
  }finally{img.close()}
 }catch{clearView('OFFLINE');delay=800}
 finally{setTimeout(refresh,delay)}
}
setInterval(()=>{
 $('time').textContent=new Date().toLocaleTimeString('uk-UA',{hour:'2-digit',minute:'2-digit'});
 if(lastFrame&&performance.now()-lastFrame>1200&&!['LOGIN','ERROR','OFFLINE'].includes(previous))clearView('OFFLINE');
},200);
refresh();
