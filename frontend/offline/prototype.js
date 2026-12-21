import {api, escape as e, options} from './api.js';
import {checkout, money, topUp} from './payments.js';
import {mountBoard} from './board.js';
let stopBoard;
const $=s=>document.querySelector(s), root=$('#root'), modal=$('#modal');
const logo='<strong class="logo"><svg viewBox="0 0 32 32"><path d="M1 3h13v6H7v20H1zM18 3h13v26h-6V9h-7zM10 14l12-4v15l-12 4z"/></svg>bpass</strong>';
const labels={log:'Журнал',users:'Користувачі',points:'Термінали',cams:'Камери',payments:'Каса',board:'Стенд'};
function routeTab(){
 const q=new URLSearchParams(location.search);
 return q.get('checkout')?'payments':Object.hasOwn(labels,q.get('tab'))?q.get('tab'):'log';
}
function saveView(){
 history.replaceState({...history.state,page,point,direction,search,scroll:window.scrollY},'');
}
async function visit(){
 if(modal.open)modal.close('navigation');
 if(document.fullscreenElement)await document.exitFullscreen().catch(()=>{});
 const state=history.state||{};
 tab=routeTab();
 page=state.page||1;
 search=state.search??search;
 direction=state.direction??direction;
 point=state.point??point;
 if(!user)return;
 const target=location.href;
 try{await render()}catch(err){
   if(location.href!==target)return;
   if(err.status===401){fail(err);return}
   const main=$('main');
   if(!main)throw err;
   main.innerHTML=`<div class="panel empty"><h2>Не вдалося відкрити розділ</h2>
     <p>Перевірте з’єднання й повторіть спробу.</p>`+btn('retry','Спробувати ще раз')+'</div>';
 }
 if(location.href===target)window.scrollTo(0,state.scroll||0);
}
async function navigate(next){
 if(user?.role_id==='viewer')next='cams';
 const url='?tab='+next;
 if(location.search===url && !modal.open){window.scrollTo(0,0);return;}
 saveView();
 history.pushState({page:1},'',url);
 await visit();
}
window.addEventListener('popstate',()=>visit().catch(fail));
window.addEventListener('pagehide',()=>{if(user)saveView()});
window.addEventListener('pageshow',ev=>{if(ev.persisted)boot().catch(fail)});
let user,demo,points=[],cams=[],people=[],grants=[],tab=routeTab(),page=1,epoch=0,toastTimer,search='',direction='',point='';
const btn=(action,text,id='',cls='')=>`<button type="button" class="${cls}" data-a="${action}" data-id="${e(id)}">${text}</button>`;
const field=(label,name,value='',type='text')=>`<label>${label}<input required type="${type}" name="${name}" value="${e(value)}" maxlength="100"></label>`;
const select=(label,name,items,chosen)=>`<label>${label}<select required name="${name}">${options(items,'name',chosen)}</select></label>`;
const directions=[{id:'in',name:'Вхід'},{id:'out',name:'Вихід'}];
const arrow=d=>d==='out'?'<span class="out">↗ Вихід</span>':'<span class="in">↘ Вхід</span>';
const terminal=c=>`<a href="/console/terminal.html?camera=${encodeURIComponent(c.id)}&from=${tab==='points'?'points':'cams'}${tab==='points'?'&monitor='+encodeURIComponent(c.access_point_id):''}">Відкрити екран</a>`;
const preview=c=>`<img class="preview" alt="Камера" src="/api/cameras/${encodeURIComponent(c)}/stream">`;
const thumb=c=>`<img class="preview" alt="Камера" data-camera="${e(c)}">`;
const liveTiles=new Map();
function stopTile(img){
 const tile=liveTiles.get(img);
 if(!tile)return;
 liveTiles.delete(img);
 clearTimeout(tile.retry);
 tile.socket?.close();
 if(tile.url)URL.revokeObjectURL(tile.url);
 img.removeAttribute('src');
}
function startTile(img){
 if(liveTiles.has(img)||document.hidden||!img.isConnected||!['cams','board'].includes(tab))return;
 const tile={};
 liveTiles.set(img,tile);
 const path='/api/cameras/'+encodeURIComponent(img.dataset.camera);
 const active=()=>liveTiles.get(img)===tile;
 function connect(){
  if(!active())return;
  const ws=tile.socket=new WebSocket((location.protocol==='https:'?'wss://':'ws://')+location.host+path+'/live');
  ws.onmessage=async ev=>{
   if(!active()||ws!==tile.socket)return;
   const old=tile.url;
   tile.url=URL.createObjectURL(ev.data);
   img.src=tile.url;
   if(old)URL.revokeObjectURL(old);
   try{await img.decode()}catch{}
   if(active()&&ws.readyState===WebSocket.OPEN)ws.send('next');
  };
  ws.onclose=ev=>{
   if(!active())return;
   if(ev.code===4401){stopTile(img);return}
   img.src=path+'/snapshot?t='+Date.now();
   tile.retry=setTimeout(connect,1500);
  };
 }
 connect();
}
const tileObserver=new IntersectionObserver(entries=>{
 for(const entry of entries){
  if(entry.isIntersecting)startTile(entry.target);
  else stopTile(entry.target);
 }
});
function resetTiles(){
 tileObserver.disconnect();
 for(const img of liveTiles.keys())stopTile(img);
}
function watchTiles(){
 resetTiles();
 if(!document.hidden&&['cams','board'].includes(tab))document.querySelectorAll('img[data-camera]').forEach(img=>tileObserver.observe(img));
}
document.addEventListener('visibilitychange',watchTiles);
window.addEventListener('pagehide',resetTiles);
window.addEventListener('pageshow',watchTiles);
const admin=()=>user.role_id==='admin';
function toast(s){clearTimeout(toastTimer);$('#toast').textContent=s;toastTimer=setTimeout(()=>$('#toast').textContent='',4500)}
function message(err){if(err.message.startsWith('USB №'))return err.message;if(err.message==='Terminal busy')return 'Дочекайтеся завершення перевірки й закриття замка.';if(err.status===404)return 'Запис уже недоступний. Оновіть сторінку.';return ({401:'Увійдіть знову',403:'Недостатньо прав',409:'Перевірте унікальність коду або доступність камери',422:'Перевірте введені дані й адресу камери',503:'Камера або моделі недоступні'})[err.status]||err.message}
function fail(err){if(err.status===401){modal.close();login()}else if(modal.open)$('#modal .error').textContent=message(err);else toast(message(err))}
function login(){
 stopBoard?.();stopBoard=null;
 resetTiles();
 epoch++;user=null;search=point=direction='';page=1;document.title='Вхід · bpass';
 root.innerHTML=`<form class="login">${logo}<h2>Вхід у систему</h2>${field('Логін','identifier',demo?'admin':'')}${field('Пароль','password',demo?'FacePass-Demo-2026!':'','password')}<p class="error"></p><button class="primary">Увійти</button></form>`;
 $('form').onsubmit=async ev=>{ev.preventDefault();try{user=await api('/auth/login','POST',Object.fromEntries(new FormData(ev.target)));await visit()}catch(err){$('.error').textContent=err.status===401?'Неправильний логін або пароль':message(err)}};
}
function table(head,rows,empty,cls=''){
 return rows.length?`<div class="panel"><table class="${cls}"><thead><tr>${head.map(x=>'<th>'+x+'</th>').join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`:`<div class="panel empty">${empty}</div>`
}
function dialog(title,body,submit,action='Зберегти'){
 modal.innerHTML=`<form><div class="bar"><h2 id="dialog-title">${title}</h2><button type="button" class="plain" aria-label="Закрити" data-a="close">✕</button></div>${body}<p role="alert" class="error"></p>${submit?`<button class="primary" type="submit">${action}</button>`:''}</form>`;
 modal.returnValue='';
 modal.showModal();
 $('#modal form').onsubmit=async ev=>{
 ev.preventDefault();const b=ev.submitter;b.disabled=true;
 try{await submit(new FormData(ev.target));if(b.isConnected){modal.close();await render()}}
 catch(err){fail(err)}finally{b.disabled=false}
 };
}
modal.onclose=()=>{
 if(modal.open)return;
 modal.replaceChildren();
 if(modal.returnValue!=='navigation' && new URLSearchParams(location.search).has('monitor')){
   if(history.state?.fromList)history.back();
   else history.replaceState(null,'','?tab=points');
 }
};
const laneLabels={
 TURNSTILE_READY:'Очікування людини', VERIFYING:'Обличчя в кадрі · перевірка',
 CHECKING_QUALITY:'Перевірка якості зображення', MULTIPLE:'У кадрі кілька облич',
 ACCESS_GRANTED:'Прохід дозволено', ACCESS_DENIED:'У доступі відмовлено',
 NOT_RECOGNIZED:'Обличчя не розпізнано', LIVENESS_FAILED:'Перевірку не пройдено',
 VERIFICATION_FAILED:'Перевірку не пройдено', CLEAR:'Очікуємо звільнення проходу',
 TURNSTILE_PAUSED:'Прохід призупинено', ERROR:'Перевірка недоступна',
 OFFLINE:'Немає відео', LOGIN:'Увійдіть знову'
};
function cameraLabel(c){
 return c.usb_index==null?c.source_type.toUpperCase():'USB №'+c.usb_index;
}
function assignment(c){
 return c.checkout?'Каса':points.find(p=>p.id===c.access_point_id)?.name||'Без термінала';
}
function cameraStatus(c){
 if(c.status==='CONFLICT')return 'Дублікат USB';
 if(!c.enabled)return 'Вимкнено';
 return ({ONLINE:'Підключено',CONNECTING:'Підключення…',RECONNECTING:'Повторне підключення…'})[c.status]||'Немає відео';
}
function accessSummary(u){
 const names=points.filter(p=>grants.some(g=>g.user_id===u.id&&g.access_point_id===p.id&&!g.schedule_id&&!g.expires_at&&!g.valid_from)).map(p=>p.name);
 return names.length?'Прямий доступ · '+names.join(', '):'Немає постійного прямого доступу';
}
function terminals(){
 const rows=points.map(p=>{
  const linked=cams.filter(c=>c.access_point_id===p.id);
  const list=linked.map(c=>`<div>${e(c.name)}<small class="${c.status==='ONLINE'?'online':'out'}">${cameraStatus(c)}</small></div>`).join('');
  const controls=admin()?`${btn('point',linked.length?'Змінити':'Вибрати камеру',p.id,linked.length?'':'primary')} ${btn('removePoint','Видалити',p.id,'danger')}`:'';
  return `<tr><td><b>${e(p.name)}</b>${p.enabled?'':' · вимкнено'}</td>
    <td>${list||'<span class="muted">Без камери</span>'}</td>
    <td>${btn('monitor','Перегляд',p.id)} ${controls}</td></tr>`;
 });
 $('#content').innerHTML=table(['Термінал','Камери',''],rows,'<h2>Терміналів ще немає</h2>','terminals');
 $('#filter').innerHTML=admin()?'<p class="steps">Додайте джерело в розділі «Камери», потім виберіть його в налаштуваннях термінала. Доступ надається в розділі «Користувачі».</p>':
  '<p class="steps">Натисніть «Перегляд», щоб бачити вхід наживо. Термінали та камери налаштовує адміністратор.</p>';
}
function readiness(){
 const saved=Number(sessionStorage.getItem('bpass.expectedCameras'));
 const online=cams.filter(c=>c.enabled).length;
 const expected=tab==='board'?5:[3,4,5].includes(saved)?saved:[3,4,5].includes(online)?online:3;
 dialog('Перевірка стенда',`<p>Перед показом підключіть телефони до Iriun. Каса використовує окрему камеру.</p>
  <label>Камер на стенді<select id="expected-cameras">${[3,4,5].map(n=>`<option value="${n}" ${expected===n?'selected':''}>${n}</option>`).join('')}</select></label>
  <label class="check"><input type="checkbox" id="check-controller">Перевіряти контролер</label>
  <button type="button" id="refresh-readiness">Перевірити ще раз</button>
  <div id="readiness-report" role="status" aria-live="polite"></div>`);
 const report=$('#readiness-report'),refresh=$('#refresh-readiness');
 const controller=new AbortController();
 let generation=0;
 modal.addEventListener('close',()=>controller.abort(),{once:true});
 async function load(){
  const request=++generation;
  refresh.disabled=true;
  report.textContent='Перевіряємо камери, моделі та профілі…';
  const count=$('#expected-cameras').value;
  const led=$('#check-controller').checked;
  sessionStorage.setItem('bpass.expectedCameras',count);
  try{
   const r=await api('/system/readiness?expected_cameras='+count+'&require_led='+led,'GET',undefined,controller.signal);
   if(!report.isConnected||request!==generation)return;
   report.innerHTML=`<h3 class="${r.ready?'in':'out'}">${r.ready?'Автоматичні перевірки пройдено':'Стенд потребує підготовки'}</h3>
    <p class="muted">${r.mode==='demo'?'Режим симуляції. Розпізнавання людей не перевіряється.':'Реальні моделі. Прохід і покупку перевірте особисто перед показом.'}</p>
    <ul class="readiness-list">${r.checks.map(c=>`<li><b class="${c.ok?'in':'out'}">${c.ok?'✓':c.required?'!':'○'} ${e(c.label)}</b><small>${e(c.detail)}</small></li>`).join('')}</ul>
    <small>Стан на ${new Date(r.checked_at*1000).toLocaleTimeString('uk-UA')}</small>`;
  }catch(err){
   if(controller.signal.aborted||request!==generation)return;
   if(err.status===401){fail(err);return}
   report.textContent='Не вдалося перевірити стенд. Перевірте з’єднання й повторіть спробу.';
  }finally{if(request===generation)refresh.disabled=false}
 }
 refresh.onclick=load;
 $('#expected-cameras').onchange=load;
 $('#check-controller').onchange=load;
 load();
}
function demoPassage(cameras,signal){
 const host=$('#demo-passage');
 if(!host)return;
 api('/users?role=member').then(users=>{
  if(signal.aborted)return;
  const enrolled=users.filter(u=>u.active&&u.enrolled&&u.consent).map(u=>({id:u.identifier,name:u.name+' · '+u.identifier}));
  if(!enrolled.length){
   host.innerHTML='Для демонстрації зареєструйте обличчя тестового користувача. '+btn('users','До користувачів');
   return;
  }
  host.innerHTML=select('Тестовий користувач','demo-member',enrolled)+select('Камера','demo-camera',cameras)+
    '<button type="button" class="primary">Змоделювати прохід</button><strong role="status"></strong>';
  const start=host.querySelector('button');
  const status=host.querySelector('strong');
  start.onclick=async()=>{
    start.disabled=true;
    status.textContent='Перевірка…';
    try{
      const session=await api('/verification','POST',{identifier:host.querySelector('[name=demo-member]').value,camera_id:host.querySelector('[name=demo-camera]').value});
      while(!signal.aborted){
        const result=await api('/verification/'+session.id);
        if(result.finished_at){
          status.textContent=result.state==='ACCESS_GRANTED'?'Прохід дозволено':result.state==='ACCESS_DENIED'?'Відмовлено. Перевірте доступ користувача до цього термінала.':'Перевірку не пройдено';
          break;
        }
        await new Promise(resolve=>setTimeout(resolve,180));
      }
    }catch(err){status.textContent=message(err)}finally{start.disabled=false}
  };
 }).catch(err=>{if(!signal.aborted)fail(err)});
}
function monitor(id,restore=false){
 const point=points.find(p=>p.id===id);
 if(!point){
   history.replaceState(null,'','?tab=points');
   toast('Термінал недоступний. Виберіть інший зі списку.');
   return;
 }
 if(!restore){
   saveView();
   history.pushState({fromList:true},'','?tab=points&monitor='+encodeURIComponent(id));
 }
 const cameras=cams.filter(c=>c.access_point_id===id);
 dialog(e(point.name),`<div class="monitor">${cameras.map(c=>`
 <section><div class="bar"><b>${e(c.name)}</b>${c.enabled?terminal(c):''}</div>
 <canvas width="640" height="360" aria-label="Відео з камери"></canvas>
 <strong role="status">${c.enabled?'Підключення…':'Камеру вимкнено'}</strong></section>`).join('')||'Камеру не призначено. '+btn('cams','До камер')}</div>
 ${demo&&cameras.some(c=>c.enabled)?'<div class="stack" id="demo-passage"></div>':''}
 <div><small>Останній дозвіл на прохід</small><div id="lastGrant">Завантаження…</div></div>`);
 const controller=new AbortController();
 const {signal}=controller;
 modal.addEventListener('close',()=>controller.abort(),{once:true});
 modal.querySelectorAll('.monitor section').forEach((section,i)=>{
   if(cameras[i].enabled)watchCamera(section,cameras[i].id,signal);
 });
 if(demo)demoPassage(cameras.filter(c=>c.enabled),signal);
 const last=$('#lastGrant');
 async function refresh(){
   if(signal.aborted)return;
   if(!document.hidden){
     try{
       const {items:[r]}=await api('/passages?point='+encodeURIComponent(id));
       last.textContent=r?[new Date(r.created_at).toLocaleString('uk-UA'),r.name||'Користувача видалено',r.camera].join(' · '):'Дозволів ще не було';
     }catch{last.textContent='Журнал недоступний'}
   }
   if(!signal.aborted)setTimeout(refresh,2000);
 }
 refresh();
}
function watchCamera(section,id,signal){
 const canvas=section.querySelector('canvas'),ctx=canvas.getContext('2d');
 const label=section.querySelector('strong');
 function show(state){
   if(label.dataset.state===state)return;
   label.dataset.state=state;
   label.textContent=laneLabels[state]||'Стан невідомий';
   label.dataset.tone=state==='ACCESS_GRANTED'?'ok':
     /DENIED|FAILED|NOT_RECOGNIZED|OFFLINE|ERROR/.test(state)?'bad':
     /VERIFYING|QUALITY|MULTIPLE/.test(state)?'busy':'idle';
 }
 async function frame(){
   if(signal.aborted)return;
   let delay=1000;
   if(!document.hidden){
     try{
       const r=await fetch('/api/cameras/'+encodeURIComponent(id)+'/terminal',{
         cache:'no-store',signal:AbortSignal.any([signal,AbortSignal.timeout(2500)])
       });
       if(!r.ok){
         ctx.clearRect(0,0,canvas.width,canvas.height);
         show(r.status===401?'LOGIN':'OFFLINE');
       }else{
         const box=JSON.parse(r.headers.get('X-Lane-Box'));
         const img=await createImageBitmap(await r.blob());
         if(canvas.width!==img.width||canvas.height!==img.height){
           canvas.width=img.width;canvas.height=img.height;
         }
         ctx.drawImage(img,0,0);
         img.close();
         show(r.headers.get('X-Lane-State'));
         if(box){
           ctx.strokeStyle=getComputedStyle(label).color;
           ctx.lineWidth=Math.max(3,canvas.width/240);
           ctx.strokeRect(...box);
         }
         delay=140;
       }
     }catch{
       ctx.clearRect(0,0,canvas.width,canvas.height);
       show('OFFLINE');
     }
   }
   if(!signal.aborted)setTimeout(frame,delay);
 }
 frame();
}
function listPeople(){
 const rows=people.filter(u=>(u.name+' '+u.identifier).toLowerCase().includes(search.toLowerCase()));
 page=Math.min(page,Math.max(1,Math.ceil(rows.length/100)));
 $('#content').innerHTML=table(['Ім’я','Код','Обличчя','Баланс',''],rows.slice((page-1)*100,page*100).map(u=>`<tr><td><b>${e(u.name)}</b></td><td>${e(u.identifier)}</td><td>${u.enrolled?'Зареєстровано':'Не додано'}<small>${e(accessSummary(u))}</small></td><td><b>${money(u.balance)}</b><small>${u.face_pay?'Оплата дозволена':'Оплата вимкнена'}</small></td><td>${admin()?btn('credit','Поповнити',u.id)+' ':''}${admin()?btn('person','Змінити',u.id):''} ${btn('enroll',u.enrolled?'Оновити фото':'Додати обличчя',u.id)} ${admin()?btn('removeUser','Видалити',u.id,'danger'):''}</td></tr>`),search?'Нічого не знайдено':'Додайте першого користувача','members')+(rows.length>100?`<footer>${page>1?btn('backUsers','← Назад'):''}<small>${page} / ${Math.ceil(rows.length/100)} · ${rows.length} користувачів</small>${page*100<rows.length?btn('moreUsers','Далі →'):''}</footer>`:'')
}
async function log(){
 const n=++epoch;
 const data=await api('/passages?'+new URLSearchParams({direction,point,page}));
 if(n!==epoch||tab!=='log')return;
 const rows=data.items.map(r=>{
 const date=new Date(r.created_at);
 return `<tr><td>${btn('photo',`<img loading="lazy" alt="Фото проходу" src="/api/passages/${r.id}/photo">`,r.id,'photo')}</td><td><b>${e(r.name)}</b><small>${e(r.identifier)}</small></td><td>${arrow(r.direction)}</td><td>${e(r.terminal)}</td><td>${date.toLocaleTimeString('uk-UA')}<small>${date.toLocaleDateString('uk-UA')}</small></td><td>${e(r.camera)}</td></tr>`});
 const html=table(['Фото','Користувач','Напрямок','Термінал','Час','Камера'],rows,`<h2>${point||direction?'Записів не знайдено':'Проходів ще немає'}</h2><p class="muted">Тут з’являться фото й час успішних перевірок на вході та виході.</p>${btn('users','До користувачів')}`,'log')+`<footer>${page>1?btn('prev','← Назад'):''}<small>Сторінка ${page}</small>${data.more?btn('next','Далі →'):''}</footer>`;
 if($('#content')._html!==html){$('#content').innerHTML=html;$('#content')._html=html}
}
async function render(){
 stopBoard?.();stopBoard=null;
 resetTiles();
 const n=++epoch;
 if(user.role_id==='viewer'&&tab!=='cams'){
   tab='cams';
   history.replaceState(null,'','?tab=cams');
 }
 const stationId=tab==='payments'?new URLSearchParams(location.search).get('checkout'):null;
 const title=stationId?'Стійка оплати':tab==='log'?'Журнал проходів':labels[tab];
 document.title=title+' · bpass';
 const pending=tab==='board'?Promise.resolve([[],[]]):Promise.all([api(tab==='log'?'/passage-terminals':'/access-points'),api('/cameras'),...(tab==='users'||(tab==='payments'&&demo)?[api('/users?role=member'),tab==='users'?api('/permissions'):[],api('/payments/balances')]:[])]);
 const add={users:['person','Додати користувача'],points:['point','Додати термінал'],cams:['cam','Додати камеру']};
 const links=Object.keys(labels).filter(k=>user.role_id!=='viewer'||k==='cams').map(k=>
   btn(k,labels[k]).replace('<button',k===tab?'<button aria-current="page"':'<button')).join('');
 root.innerHTML=`<header><a class="home" aria-label="bpass — на головну" href="?tab=${user.role_id==='viewer'?'cams':'log'}">${logo}</a>
 <nav aria-label="Розділи">${links}</nav>
 <div class="account">${demo?'<span class="demo-badge">Демо</span>':''}${user.role_id!=='viewer'?btn('readiness','Перевірка стенда','','plain'):''}${btn('logout','Вийти','','plain')}</div></header>
 <main><div class="bar"><h1>${title}</h1>${stationId?btn('payments','← До каси'):admin()&&add[tab]?btn(add[tab][0],'+ '+add[tab][1],'','primary'):''}</div>
 <div id="filter"></div><div id="content" aria-busy="true"></div></main>`;
 const action=$('main .bar .primary');
 if(action)action.disabled=true;
 const result=await pending;
 if(n!==epoch)return;
 [points,cams,people=[],grants=[]]=result;
 const balances=new Map((result[4]||[]).map(w=>[w.id,w]));
 people.forEach(u=>Object.assign(u,balances.get(u.id)));
 if(action)action.disabled=false;
 $('#content').removeAttribute('aria-busy');
 if(tab==='board'){
   stopBoard=mountBoard($('main'),{laneLabels,fail,watchTiles,resetTiles});
 }else if(tab==='log'){
 if(!points.some(p=>p.id===point))point='';
 $('#filter').innerHTML=`<div class="filters"><select aria-label="Термінал" id="point"><option value="">Усі термінали</option>${options(points,'name',point)}</select><select aria-label="Напрямок" id="direction"><option value="">Вхід і вихід</option>${options(directions,'name',direction)}</select><small>Вхід і вихід чергуються для кожної людини. Фактичний рух не відстежується.</small></div>`;
 $('#filter').onchange=()=>{point=$('#point').value;direction=$('#direction').value;page=1;log().catch(fail)};
 await log();
 }else if(tab==='users'){
 $('#filter').innerHTML=`<div class="filters"><input type="search" placeholder="Ім’я або код" aria-label="Пошук" value="${e(search)}"></div>`;
 if(!admin())$('#filter').insertAdjacentHTML('beforeend','<p class="steps">Знайдіть профіль за іменем або кодом і виберіть «Додати обличчя». Нові профілі та права доступу створює адміністратор.</p>');
 $('#filter input').oninput=ev=>{search=ev.target.value;page=1;listPeople()};listPeople()
 }else if(tab==='payments'){
 checkout($('#content'),cams,demo,people,admin(),fail,stationId);
 }else if(tab==='points'){
 terminals();
 const monitorId=new URLSearchParams(location.search).get('monitor');
 if(monitorId)monitor(monitorId,true);
 }else{
 $('#content').innerHTML=`<div class="grid">${cams.map(c=>`<article class="panel">${c.status==='ONLINE'?thumb(c.id):'<div class="preview">Немає відео</div>'}<section class="stack"><div><h2>${e(c.name)}</h2><span class="muted">${e(cameraLabel(c))} · ${e(assignment(c))}</span><small class="${c.status==='ONLINE'?'online':'out'}">${e(c.status==='CONFLICT'?c.error:cameraStatus(c))}</small></div><div class="row">${c.enabled&&c.access_point_id?terminal(c):c.checkout&&c.enabled&&user.role_id!=='viewer'?`<a href="/console/?checkout=${encodeURIComponent(c.id)}">Відкрити касу</a>`:''}${admin()?btn('cam','Змінити',c.id)+' '+btn('removeCam','Видалити',c.id,'danger'):''}</div></section></article>`).join('')||'Додайте першу камеру'}</div>`;
 watchTiles();
 }
}
function removeCamera(id){
 const camera=cams.find(c=>c.id===id);
 if(!camera||!admin())return;
 const last=camera.access_point_id&&!cams.some(c=>c.id!==id&&c.access_point_id===camera.access_point_id&&c.enabled);
 dialog('Видалити камеру?',`<strong>${e(camera.name)}</strong>
 <small>${e(cameraLabel(camera))} · ${e(assignment(camera))}</small>
 <p>Відеопотік зупиниться, налаштування камери буде видалено.</p>
 ${camera.checkout?'<p>Ця камера більше не буде доступна для оплати.</p>':last?'<p>На цьому терміналі не залишиться увімкнених камер.</p>':''}
 <p>Термінали, записи проходів із фото та історія оплат збережуться.</p>
 ${btn('close','Скасувати')}`,async()=>{
  await api('/cameras/'+encodeURIComponent(id),'DELETE');
  toast('Камеру видалено');
 },'Видалити камеру');
 $('#modal [type=submit]').className='destructive';
 $('#modal [data-a=close]:not(.plain)').focus();
}
function removeUser(id){
 const member=people.find(u=>u.id===id);
 if(!member||!admin())return;
 dialog('Видалити користувача?',`<strong>${e(member.name)} · ${e(member.identifier)}</strong>
 <p>Буде видалено профіль, шаблон обличчя, дозволи й усі записи проходів цієї людини разом із фото.</p>
 <p>Залишок ${money(member.balance)} буде втрачено. Історія операцій залишиться без імені й коду.</p>
 <p>Цю дію неможливо скасувати.</p>${btn('close','Скасувати')}`,async()=>{
  await api('/users/'+encodeURIComponent(id),'DELETE');
  toast('Користувача видалено');
 },'Видалити користувача');
 $('#modal [type=submit]').className='destructive';
 $('#modal [data-a=close]:not(.plain)').focus();
}
function person(id){
 const u=people.find(x=>x.id===id);
 const own=grants.filter(g=>g.user_id===id&&!g.schedule_id&&!g.valid_from&&!g.expires_at);
 dialog(u?'Змінити користувача':'Додати користувача',field('Ім’я','name',u?.name)+(u?`<small>Код користувача · ${e(u.identifier)}</small>`:'<small>Код буде створено автоматично</small>')+
 `<label class="check"><input type="checkbox" name="face_pay" ${u?.face_pay?'checked':''}>Є згода користувача на оплату обличчям</label>
 <fieldset><legend>Доступ до терміналів</legend>${points.map(p=>`<label class="check"><input name="points" type="checkbox" value="${e(p.id)}" ${own.some(g=>g.access_point_id===p.id)?'checked':''}>${e(p.name)}</label>`).join('')||'Створіть термінал у розділі «Термінали»'}</fieldset>`,async f=>{
 const data={name:f.get('name').trim(),active:u?!!u.active:true};
 data.terminal_ids=f.getAll('points');
 data.face_pay=f.has('face_pay');
 const created=await api('/users'+(u?'/'+id:''),u?'PUT':'POST',data);
 const key=id||created.id;
 if(!u){page=1;search='';await render();toast('Код користувача · '+created.identifier);enroll(key)}
 })
}
function guide(reason){
 return ({
  FACE_CENTER:'Погляньте прямо.',
  FACE_TURN:'Трохи поверніть голову вбік і затримайтеся.',
  FACE_RETURN:'Поверніться до центру.',
  'Liveness uncertain':'Живість не підтверджена. Додайте світла й подивіться прямо.',
  'Liveness failed':'Перевірку живості не пройдено. Реєстрацію скасовано.',
  'No face in frame':'Обличчя не видно. Станьте перед камерою.',
  'Exactly one face must be visible':'У кадрі має бути лише одна людина.',
  'Keep the entire face inside the camera view':'Трохи відсуньтеся, щоб було видно все обличчя.',
  'Move closer to the camera':'Підійдіть ближче до камери.',
  'Face blurred':'Зображення нечітке. Завмріть і дайте камері сфокусуватися.',
  'Too dark':'Затемно. Додайте світла перед обличчям.',
  'Too bright':'Забагато світла. Відверніться від яскравого джерела.',
  'Camera unavailable':'Камера недоступна. Перевірте підключення.',
  'Inconsistent enrollment samples':'Кадри надто різні. Дивіться прямо й повторіть спробу.',
  'Face alignment uncertain':'Тримайте голову рівно.',
  'Inference failed':'Помилка обробки відео. Повторіть спробу.'
 })[reason]||'Дивіться прямо в камеру.'
}
function enroll(id){
 const member=people.find(u=>u.id===id);
 const granted=new Set(grants.filter(g=>g.user_id===id).map(g=>g.access_point_id));
 const priority=c=>Number(c.status==='ONLINE')*4+Number(granted.has(c.access_point_id))*2+Number(!c.checkout);
 const available=cams.filter(c=>c.enabled&&(c.access_point_id||c.checkout)).sort((a,b)=>priority(b)-priority(a));
 if(!available.length){dialog('Обличчя','Спочатку призначте ввімкнену камеру терміналу або касі. '+btn('cams','До камер'));return}
 dialog('Реєстрація обличчя',`<div><b>${e(member.name)} · ${e(member.identifier)}</b><small>${e(accessSummary(member))}</small></div>`+select('Камера','camera',available.map(c=>({id:c.id,name:c.name+' · '+assignment(c)+' · '+cameraStatus(c)})))+`<div id="live">${preview(available[0].id)}</div><p>Дивіться прямо в камеру, доки система збере три кадри. Стежте за підказками під відео.</p><label class="check"><input required type="checkbox">Є згода на розпізнавання обличчя та збереження фото проходів</label><p id="progress"></p>`,async f=>{
 const progress=$('#progress');
 const camera=$('#modal select');
 camera.disabled=true;
 $('#modal .error').textContent='';
 progress.setAttribute('role','status');
 progress.textContent='Підключаємо камеру…';
 let session;
 try{
  const row=await api('/enrollment','POST',{user_id:id,camera_id:f.get('camera'),consent:true,hands_free:granted.size>0||!available.find(c=>c.id===f.get('camera'))?.checkout});
  session=row.id;
  const started=Date.now();
  while(modal.open&&progress.isConnected){
   const result=await api('/verification/'+session);
   if(!progress.isConnected||!modal.open)return;
   if(result.finished_at){
    session=null;
    progress.textContent='';
    if(result.state!=='STANDBY'){
     if(result.reason==='Verification timed out')throw Error('Час вичерпано. '+guide(result.liveness_reason)+' Повторіть спробу.');
     throw Error(guide(result.reason));
    }
    toast('Обличчя зареєстровано');return
   }
   const seconds=Math.max(0,45-Math.floor((Date.now()-started)/1000));
   progress.textContent='Кадрів: '+(result.samples??0)+' з 3 · '+seconds+' с. '+guide(result.reason);
   await new Promise(r=>setTimeout(r,300));
  }
 }finally{
  camera.disabled=false;
  progress.textContent='';
  if(session)await api('/enrollment/'+session+'/cancel','POST').catch(()=>{});
 }
 },'Зареєструвати');
 $('#modal select').onchange=ev=>$('#live').innerHTML=preview(ev.target.value)
}
function removePoint(id){
 const p=points.find(item=>item.id===id);
 const linked=cams.filter(c=>c.access_point_id===id).map(c=>e(c.name));
 dialog('Видалити термінал?',`<strong>${e(p.name)}</strong>
 ${linked.length?'<p>Буде від’єднано: '+linked.join(', ')+'. Камери залишаться в системі.</p>':''}
 <p>Дозволи цього термінала буде скасовано. Попередні записи та фото залишаться в журналі.</p>
 ${btn('close','Скасувати')}`,async()=>{
 await api('/access-points/'+encodeURIComponent(id),'DELETE');
 if(point===id)point='';
 toast('Термінал видалено')
 },'Видалити термінал');
 $('#modal [type=submit]').className='destructive';
 $('#modal button.plain').focus()
}
function pointForm(id){
 const p=points.find(x=>x.id===id);
 const available=cams.filter(c=>!c.checkout&&(!c.access_point_id||c.access_point_id===id));
 const linked=available.filter(c=>c.access_point_id===id);
 const choices=available.map(c=>`<label class="check">
  <input type="checkbox" name="camera_ids" value="${e(c.id)}" ${linked.includes(c)?'checked':''} ${c.status==='CONFLICT'&&!linked.includes(c)?'disabled':''}>
  <span>${e(c.name)}<small>${e(cameraLabel(c))} · ${cameraStatus(c)}</small></span></label>`).join('');
 const help=available.length?'Щоб від’єднати камеру, зніміть позначку.':'Вільних камер немає. Додайте камеру в розділі «Камери» або від’єднайте її від іншого термінала.';
 dialog(p?'Змінити термінал':'Додати термінал',field('Назва','name',p?.name)+
  `<fieldset class="point-cameras"><legend>Камери термінала</legend>${choices}<small>${help}</small></fieldset>`,async f=>{
   const selected=f.getAll('camera_ids');
   const changed=selected.length!==linked.length||linked.some(c=>!selected.includes(c.id));
   await api('/access-points'+(p?'/'+encodeURIComponent(id):''),p?'PUT':'POST',{
    name:f.get('name'),zone_id:p?.zone_id,unlock_seconds:p?.unlock_seconds,enabled:p?!!p.enabled:true,
    camera_ids:changed?selected:undefined
   });
   toast(p?'Термінал оновлено':'Термінал додано');
 })
}
function setupCameraPreview(type,src){
 const box=$('#camera-preview'),image=$('#camera-frame'),note=$('#preview-note'),button=$('#preview-toggle');
 let controller,timer;
 function stop(message=''){
  clearTimeout(timer);
  controller?.abort();
  controller=null;
  image.removeAttribute('src');
  image.hidden=true;
  note.textContent=message;
  button.textContent='Переглянути';
 }
 async function start(){
  if(!modal.open||!box.isConnected||!src.value.trim())return;
  stop('Підключення…');
  const current=controller=new AbortController();
  button.textContent='Зупинити';
  try{
   const res=await fetch('/api/cameras/preview',{
    method:'POST',signal:current.signal,headers:{'Content-Type':'application/json','X-FacePass-Client':'console'},
    body:JSON.stringify({name:'preview',source_type:type.value,source:src.value.trim()})
   });
   if(!res.ok){
    if(controller===current)stop(res.status===409?'Камера вже підключена.':res.status===422?'Перевірте джерело камери.':'Передогляд недоступний.');
    return;
   }
   const reader=res.body.pipeThrough(new TextDecoderStream()).getReader();
   let pending='';
   while(controller===current){
    const {value,done}=await reader.read();
    if(done||controller!==current)break;
    const lines=(pending+value).split('\n');
    pending=lines.pop();
    if(lines.length){
     image.src='data:image/jpeg;base64,'+lines.at(-1);
     image.hidden=false;
     note.textContent='Наживо';
    }
   }
   if(controller===current){
    const droid=$('#devices')?.selectedOptions[0]?.text.includes('DroidCam');
    stop(droid?'DroidCam не передає відео. Перевірте зображення в DroidCam Client і натисніть «Переглянути».':'Немає відео. Перевірте камеру й повторіть спробу.');
   }
  }catch{
   if(controller===current)stop('Не вдалося підключити камеру.');
  }
 }
 function update(){
  const source=src.value.trim();
  const usb=['usb','virtual'].includes(type.value);
  stop(usb?'Виберіть камеру для передогляду.':'Вкажіть джерело для передогляду.');
  button.disabled=!source;
  if(!source)return;
  note.textContent='Передогляд';
  if((usb&&/^\d{1,3}$/.test(source))||type.value==='synthetic')timer=setTimeout(start,320);
 }
 button.onclick=()=>controller?stop('Передогляд зупинено'):start();
 src.addEventListener('input',update);
 modal.addEventListener('close',()=>stop(),{once:true});
 return {stop,update};
}

function cameraForm(id){
 const c=cams.find(x=>x.id===id);

 const types=demo?['synthetic','usb','rtsp','http']:['usb','rtsp','http'];
 if(c&&!types.includes(c.source_type))types.push(c.source_type);
 dialog(c?'Змінити камеру':'Додати камеру',field('Назва','name',c?.name)+select('Тип','source_type',types.map(id=>({id,name:id.toUpperCase()})),c?.source_type)+
 `<div id="device-picker" hidden><div class="bar"><label for="devices">Камери на сервері</label><button type="button" id="refresh-devices">Оновити</button></div>
 <select id="devices"></select><small id="device-status" role="status"></small></div>
 <label><span id="sourceLabel"></span><input name="source" maxlength="2048" autocomplete="off" ${c?'':'required'}></label>
 ${c?'':`<section id="camera-preview">
 <div class="bar"><small role="status" id="preview-note"></small><button type="button" id="preview-toggle">Переглянути</button></div>
 <img id="camera-frame" alt="Передогляд вибраної камери" hidden></section>`}
 ${c?.access_point_id?`<small>Термінал «${e(assignment(c))}». Змінити прив’язку можна в розділі «Термінали».</small>`:
 `<label class="check"><input type="checkbox" name="checkout" ${c?.checkout?'checked':''}>Камера каси</label>
 <small>Камеру для входу виберіть у розділі «Термінали».</small>`}
 <label class="check"><input type="checkbox" name="enabled" ${!c||c.enabled?'checked':''}>Увімкнено</label>`,async f=>{
 livePreview?.stop('Передогляд зупинено');
 const body=Object.fromEntries(f);body.checkout=f.has('checkout');body.enabled=f.has('enabled');body.source=body.source.trim()||'[configured]';
 if(c)for(const key of ['width','height','capture_fps','inference_fps','priority','reconnect_timeout'])body[key]=c[key];
 await api('/cameras'+(c?'/'+id:''),c?'PUT':'POST',body)
 });
 const type=$('[name=source_type]'),src=$('[name=source]');
 const picker=$('#device-picker'),devices=$('#devices'),refresh=$('#refresh-devices'),status=$('#device-status');
 const manual=src.parentElement;
 const livePreview=c?null:setupCameraPreview(type,src);
 let request=0;
 function choose(){
  const custom=devices.value==='manual';
  manual.hidden=!custom;
  manual.style.display=custom?'':'none';
  src.required=custom&&c?.source_type!==type.value;
  src.value=custom?'':devices.value;
  livePreview?.update();
  if(custom)src.focus();
 }
 async function discover(){
  livePreview?.stop();
  const token=++request;
  refresh.disabled=true;
  status.textContent='Пошук камер…';
  let rows=[],failed=false;
  try{rows=await api('/cameras/devices')}catch{failed=true}
  if(token!==request||!picker.isConnected||picker.hidden)return;
  refresh.disabled=false;
  const current=src.value||String(c?.usb_index??'');
  devices.replaceChildren(new Option('Виберіть камеру',''));
  for(const device of rows){
   const busy=cams.some(x=>x.enabled&&x.id!==id&&x.usb_index===device.index);
   const option=new Option('№'+device.index+' · '+device.name+(busy?' · уже підключено':''),String(device.index));
   option.disabled=busy;
   devices.add(option);
  }
  devices.add(new Option('Ввести номер вручну','manual'));
  const match=[...devices.options].find(o=>o.value===current&&current!==''&&!o.disabled);
  devices.value=match?current:!rows.length||current!==''?'manual':'';
  status.textContent=failed?'Не вдалося отримати список. Введіть номер вручну.':!rows.length?'Камер не знайдено. Введіть номер вручну або оновіть список.':'';
  devices.required=true;
  if(devices.value==='manual'){
   manual.hidden=false;manual.style.display='';src.required=c?.source_type!==type.value;
   livePreview?.update();
  }else{
   choose();
  }
 }
 devices.onchange=choose;
 refresh.onclick=discover;
 function hint(){
 request++;
 devices.required=false;
 picker.hidden=!['usb','virtual'].includes(type.value);
 manual.hidden=false;manual.style.display='';
 devices.replaceChildren(new Option('Ввести номер вручну','manual'));
 const same=c&&c.source_type===type.value;
 src.required=!same;src.value='';src.placeholder=same?(c.usb_index!=null?'Зараз USB №'+c.usb_index+' · порожнє поле зберігає номер':'Залиште порожнім, щоб зберегти джерело'):type.value==='usb'?'0':type.value==='synthetic'?'1':type.value+'://…';
 $('#sourceLabel').textContent=type.value==='synthetic'?'Номер демосцени':['usb','virtual'].includes(type.value)?'Номер камери':'Адреса відеопотоку';
 const inUse=cams.filter(x=>x.enabled&&x.id!==id&&x.usb_index!=null);
 let note=$('#source-note');
 if(!note){note=document.createElement('small');note.id='source-note';src.after(note)}
 note.textContent=type.value==='synthetic'?'Демосцена без реального відео.':type.value==='usb'?(inUse.length?'Уже підключено: '+inUse.map(x=>'USB №'+x.usb_index+' — '+x.name).join(', ')+'. Щоб використати ту саму камеру, змініть її призначення.':'Введіть номер камери на комп’ютері сервера.'):'Уведіть адресу відеопотоку.';
 livePreview?.update();
 if(!picker.hidden)discover();
 }
 type.onchange=hint;hint()
}
document.addEventListener('click',async ev=>{
 const button=ev.target.closest('[data-a]');if(!button)return;
 const {a,id}=button.dataset;
 try{
 if(Object.hasOwn(labels,a))await navigate(a);
 else if(a==='retry')await visit();
 else if(a==='readiness')readiness();
 else if(a==='logout'){await api('/auth/logout','POST');login()}
 else if(a==='close')modal.close();
 else if(a==='credit'&&admin())topUp(people.find(u=>u.id===id),dialog,toast);
 else if(a==='person')person(id);
 else if(a==='removeUser')removeUser(id);
 else if(a==='monitor')monitor(id);
 else if(a==='point')pointForm(id);
 else if(a==='removePoint')removePoint(id);
 else if(a==='moreUsers'||a==='backUsers'){page+=a==='moreUsers'?1:-1;listPeople()}
 else if(a==='cam')cameraForm(id);
 else if(a==='removeCam')removeCamera(id);
 else if(a==='enroll')enroll(id);
 else if(a==='photo')dialog('Фото проходу',`<img class="large" alt="Фото проходу" src="/api/passages/${id}/photo">`);
 else if(a==='next'||a==='prev'){page+=a==='next'?1:-1;await log()}
 }catch(err){fail(err)}
});
function bootError(err){
 if(err.status===401){login();return}
 root.innerHTML=`<div class="login">${logo}<h2>Немає зв’язку з bpass</h2>
 <a href="">Спробувати ще раз</a><a href="/console/">До консолі</a></div>`;
}
async function boot(){
 tab=routeTab();
 demo=(await (await fetch('/health')).json()).mode==='demo';
 user=await api('/auth/me');await visit()
}
boot().catch(bootError);
setInterval(()=>{
 if(!user||modal.open||document.hidden||!$('#content')||$('#content').hasAttribute('aria-busy'))return;
 if(tab==='log'&&page===1&&$('#point'))log().catch(fail);
 if(tab==='cams')api('/cameras').then(rows=>{
 if(tab==='cams'&&!modal.open&&rows.some(c=>cams.find(x=>x.id===c.id)?.status!==c.status))return render()
 }).catch(fail)
},4000);
