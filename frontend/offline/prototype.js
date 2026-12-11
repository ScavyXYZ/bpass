import {api, escape as e, options} from './api.js';
const $=s=>document.querySelector(s), root=$('#root'), modal=$('#modal');
const logo='<strong class="logo"><svg viewBox="0 0 32 32"><path d="M1 3h13v6H7v20H1zM18 3h13v26h-6V9h-7zM10 14l12-4v15l-12 4z"/></svg>bpass</strong>';
const labels={log:'Журнал',users:'Користувачі',points:'Термінали',cams:'Камери'};
let user,demo,points=[],cams=[],people=[],grants=[],tab='log',page=1,epoch=0,toastTimer,search='',direction='',point='';
const btn=(action,text,id='',cls='')=>`<button type="button" class="${cls}" data-a="${action}" data-id="${e(id)}">${text}</button>`;
const field=(label,name,value='',type='text')=>`<label>${label}<input required type="${type}" name="${name}" value="${e(value)}" maxlength="100"></label>`;
const select=(label,name,items,chosen)=>`<label>${label}<select required name="${name}">${options(items,'name',chosen)}</select></label>`;
const directions=[{id:'in',name:'Вхід'},{id:'out',name:'Вихід'}];
const arrow=d=>d==='out'?'<span class="out">↗ Вихід</span>':'<span class="in">↘ Вхід</span>';
const terminal=c=>`<a target="_blank" rel="noopener" href="/console/terminal.html?camera=${encodeURIComponent(c.id)}">Відкрити екран</a>`;
const preview=c=>`<img class="preview" alt="Камера" src="/api/cameras/${encodeURIComponent(c)}/stream">`;
const thumb=c=>`<img class="preview" loading="lazy" alt="Камера" data-camera="${e(c)}" src="/api/cameras/${encodeURIComponent(c)}/snapshot">`;
const admin=()=>user.role_id==='admin';
function toast(s){clearTimeout(toastTimer);$('#toast').textContent=s;toastTimer=setTimeout(()=>$('#toast').textContent='',4500)}
function message(err){if(err.message==='Terminal busy')return 'Дочекайтеся завершення перевірки й закриття замка.';if(err.status===404)return 'Запис уже недоступний. Оновіть сторінку.';return ({401:'Увійдіть знову',403:'Недостатньо прав',409:'Перевірте унікальність коду або доступність камери',422:'Перевірте введені дані й адресу камери',503:'Камера або моделі недоступні'})[err.status]||err.message}
function fail(err){if(err.status===401){modal.close();login()}else if(modal.open)$('#modal .error').textContent=message(err);else toast(message(err))}
function login(){
 epoch++;user=null;
 root.innerHTML=`<form class="login">${logo}<h2>Вхід у систему</h2>${field('Логін','identifier',demo?'admin':'')}${field('Пароль','password',demo?'FacePass-Demo-2026!':'','password')}<p class="error"></p><button class="primary">Увійти</button></form>`;
 $('form').onsubmit=async ev=>{ev.preventDefault();try{user=await api('/auth/login','POST',Object.fromEntries(new FormData(ev.target)));await render()}catch(err){$('.error').textContent=err.status===401?'Неправильний логін або пароль':message(err)}};
}
function table(head,rows,empty,cls=''){
 return rows.length?`<div class="panel"><table class="${cls}"><thead><tr>${head.map(x=>'<th>'+x+'</th>').join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`:`<div class="panel empty">${empty}</div>`
}
function dialog(title,body,submit,action='Зберегти'){
 modal.innerHTML=`<form><div class="bar"><h2 id="dialog-title">${title}</h2><button type="button" class="plain" aria-label="Закрити" data-a="close">✕</button></div>${body}<p role="alert" class="error"></p>${submit?`<button class="primary" type="submit">${action}</button>`:''}</form>`;
 modal.showModal();
 $('#modal form').onsubmit=async ev=>{
 ev.preventDefault();const b=ev.submitter;b.disabled=true;
 try{await submit(new FormData(ev.target));if(b.isConnected){modal.close();await render()}}
 catch(err){fail(err)}finally{b.disabled=false}
 };
}
modal.onclose=()=>{if(!modal.open)modal.replaceChildren()};
function listPeople(){
 const rows=people.filter(u=>(u.name+' '+u.identifier).toLowerCase().includes(search.toLowerCase()));
 $('#content').innerHTML=table(['Ім’я','Код','Обличчя',''],rows.slice((page-1)*100,page*100).map(u=>`<tr><td><b>${e(u.name)}</b></td><td>${e(u.identifier)}</td><td>${u.enrolled?'Зареєстровано':'Не додано'}</td><td>${admin()?btn('person','Змінити',u.id):''} ${btn('enroll',u.enrolled?'Оновити фото':'Додати обличчя',u.id)}</td></tr>`),search?'Нічого не знайдено':'Додайте першого користувача')+(rows.length>100?`<footer>${page>1?btn('backUsers','← Назад'):''}<small>${page} / ${Math.ceil(rows.length/100)} · ${rows.length} користувачів</small>${page*100<rows.length?btn('moreUsers','Далі →'):''}</footer>`:'')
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
 const n=++epoch;
 if(user.role_id==='viewer')tab='cams';
 const result=await Promise.all([api(tab==='log'?'/passage-terminals':'/access-points'),api('/cameras'),...(tab==='users'?[api('/users?role=member'),api('/permissions')]:[])]);
 if(n!==epoch)return;
 [points,cams,people=[],grants=[]]=result;
 const add={users:['person','Додати користувача'],points:['point','Додати термінал'],cams:['cam','Додати камеру']};
 root.innerHTML=`<header>${logo}<nav>${Object.keys(labels).filter(k=>user.role_id!=='viewer'||k==='cams').map(k=>btn(k,labels[k]).replace('<button',`<button aria-current="${tab===k}"`)).join('')}</nav>${btn('logout','Вийти','','plain')}</header><main><div class="bar"><h1>${tab==='log'?'Журнал проходів':labels[tab]}</h1>${admin()&&add[tab]?btn(add[tab][0],'+ '+add[tab][1],'','primary'):''}</div><div id="filter"></div><div id="content"></div></main>`;
 if(tab==='log'){
 if(!points.some(p=>p.id===point))point='';
 $('#filter').innerHTML=`<div class="filters"><select aria-label="Термінал" id="point"><option value="">Усі термінали</option>${options(points,'name',point)}</select><select aria-label="Напрямок" id="direction"><option value="">Вхід і вихід</option>${options(directions,'name',direction)}</select><small>Лише дозволені проходи</small></div>`;
 $('#filter').onchange=()=>{point=$('#point').value;direction=$('#direction').value;page=1;log().catch(fail)};
 await log();
 }else if(tab==='users'){
 $('#filter').innerHTML=`<div class="filters"><input type="search" placeholder="Ім’я або код" aria-label="Пошук" value="${e(search)}"></div>`;
 $('#filter input').oninput=ev=>{search=ev.target.value;page=1;listPeople()};listPeople()
 }else if(tab==='points'){
 $('#content').innerHTML=table(['Термінал','Напрямок','Камери',''],points.map(p=>`<tr><td><b>${e(p.name)}</b>${p.enabled?'':' · вимкнено'}</td><td>${arrow(p.direction)}</td><td>${cams.filter(c=>c.access_point_id===p.id).map(c=>e(c.name)).join(', ')||'Не призначено'}</td><td>${admin()?btn('point','Змінити',p.id)+' '+btn('removePoint','Видалити',p.id,'danger'):''}</td></tr>`),'<h2>Терміналів ще немає</h2><p>Створіть термінал і виберіть напрямок проходу.</p>','terminals')
 }else{
 $('#content').innerHTML=`<div class="grid">${cams.map(c=>`<article class="panel">${c.status==='ONLINE'?thumb(c.id):'<div class="preview">Немає відео</div>'}<section class="stack"><div><h2>${e(c.name)}</h2><span class="muted">${e(c.source_type.toUpperCase())} · ${e(points.find(p=>p.id===c.access_point_id)?.name||'Без термінала')}</span></div><div class="row">${c.enabled&&c.access_point_id?terminal(c):''}${admin()?btn('cam','Змінити',c.id):''}</div></section></article>`).join('')||'Додайте першу камеру'}</div>`
 }
}
function person(id){
 const u=people.find(x=>x.id===id);
 const own=grants.filter(g=>g.user_id===id&&!g.schedule_id&&!g.valid_from&&!g.expires_at);
 dialog(u?'Змінити користувача':'Додати користувача',field('Ім’я','name',u?.name)+field('Код користувача','identifier',u?.identifier)+
 `<fieldset><legend>Доступ до терміналів</legend>${points.map(p=>`<label class="check"><input name="points" type="checkbox" value="${e(p.id)}" ${own.some(g=>g.access_point_id===p.id)?'checked':''}>${e(p.name)} · ${p.direction==='out'?'Вихід':'Вхід'}</label>`).join('')||'Створіть термінал у розділі «Термінали»'}</fieldset>`,async f=>{
 const data={name:f.get('name').trim(),identifier:f.get('identifier').trim(),active:u?!!u.active:true};
 data.terminal_ids=f.getAll('points');
 const created=await api('/users'+(u?'/'+id:''),u?'PUT':'POST',data);
 const key=id||created.id;
 if(!u){page=1;search='';await render();enroll(key)}
 })
}
function guide(reason){
 return ({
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
 const available=cams.filter(c=>c.enabled&&c.access_point_id).sort((a,b)=>Number(b.status==='ONLINE')-Number(a.status==='ONLINE'));
 if(!available.length){dialog('Обличчя','Спочатку додайте камеру й призначте їй термінал.');return}
 dialog('Реєстрація обличчя',select('Камера','camera',available)+`<div id="live">${preview(available[0].id)}</div><p>Погляньте прямо в камеру й тримайте голову рівно.</p><label class="check"><input required type="checkbox">Є згода на розпізнавання обличчя та збереження фото проходів</label><p id="progress"></p>`,async f=>{
 const progress=$('#progress');
 const camera=$('#modal select');
 camera.disabled=true;
 $('#modal .error').textContent='';
 progress.setAttribute('role','status');
 progress.textContent='Підключаємо камеру…';
 let session;
 try{
  const row=await api('/enrollment','POST',{user_id:id,camera_id:f.get('camera'),consent:true,hands_free:true});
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
 dialog('Видалити термінал?',`<strong>${e(p.name)} · ${p.direction==='out'?'Вихід':'Вхід'}</strong>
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
 dialog(p?'Змінити термінал':'Додати термінал',field('Назва','name',p?.name)+select('Напрямок','direction',directions,p?.direction),async f=>{
 await api('/access-points'+(p?'/'+id:''),p?'PUT':'POST',{...Object.fromEntries(f),zone_id:p?.zone_id,unlock_seconds:p?.unlock_seconds,enabled:p?!!p.enabled:true});
 if(!p)toast('Термінал додано. Призначте йому камеру й надайте користувачам доступ.')
 })
}
function cameraForm(id){
 const c=cams.find(x=>x.id===id);

 const types=['usb','rtsp','http',...(demo?['synthetic']:[])];
 if(c&&!types.includes(c.source_type))types.push(c.source_type);
 dialog(c?'Змінити камеру':'Додати камеру',field('Назва','name',c?.name)+select('Термінал','access_point_id',[{id:'none',name:'Без термінала'},...points],c?(c.access_point_id||'none'):points[0]?.id)+select('Тип','source_type',types.map(id=>({id,name:id.toUpperCase()})),c?.source_type)+
 `<label><span id="sourceLabel"></span><input name="source" maxlength="2048" autocomplete="off" ${c?'':'required'}></label><label class="check"><input type="checkbox" name="enabled" ${!c||c.enabled?'checked':''}>Увімкнено</label>`,async f=>{
 const body=Object.fromEntries(f);if(body.access_point_id==='none')body.access_point_id=null;body.enabled=f.has('enabled');body.source=body.source.trim()||'[configured]';
 if(c)for(const key of ['width','height','capture_fps','inference_fps','priority','reconnect_timeout'])body[key]=c[key];
 await api('/cameras'+(c?'/'+id:''),c?'PUT':'POST',body)
 });
 const type=$('[name=source_type]'),src=$('[name=source]');
 function hint(){
 const same=c&&c.source_type===type.value;
 src.required=!same;src.value='';src.placeholder=same?'Залиште порожнім, щоб зберегти джерело':type.value==='usb'?'0':type.value==='synthetic'?'1':type.value+'://…';
 $('#sourceLabel').textContent=['usb','virtual','synthetic'].includes(type.value)?'Номер камери':'Адреса відеопотоку'
 }
 type.onchange=hint;hint()
}
document.addEventListener('click',async ev=>{
 const button=ev.target.closest('[data-a]');if(!button)return;
 const {a,id}=button.dataset;
 try{
 if(a in labels){modal.close();tab=a;page=1;await render()}
 else if(a==='logout'){await api('/auth/logout','POST');login()}
 else if(a==='close')modal.close();
 else if(a==='person')person(id);
 else if(a==='point')pointForm(id);
 else if(a==='removePoint')removePoint(id);
 else if(a==='moreUsers'||a==='backUsers'){page+=a==='moreUsers'?1:-1;listPeople()}
 else if(a==='cam')cameraForm(id);
 else if(a==='enroll')enroll(id);
 else if(a==='photo')dialog('Фото проходу',`<img class="large" alt="Фото проходу" src="/api/passages/${id}/photo">`);
 else if(a==='next'||a==='prev'){page+=a==='next'?1:-1;await log()}
 }catch(err){fail(err)}
});
async function boot(){
 demo=(await (await fetch('/health')).json()).mode==='demo';
 user=await api('/auth/me');await render()
}
boot().catch(fail);
setInterval(()=>{
 if(!user||modal.open||document.hidden)return;
 if(tab==='cams')document.querySelectorAll('img[data-camera]').forEach(img=>{
   if(img.getBoundingClientRect().top<innerHeight&&img.getBoundingClientRect().bottom>0)
     img.src='/api/cameras/'+encodeURIComponent(img.dataset.camera)+'/snapshot?t='+Date.now()
 });
 if(tab==='log'&&page===1&&$('#point'))log().catch(fail);
 if(tab==='cams')api('/cameras').then(rows=>{
 if(tab==='cams'&&!modal.open&&rows.some(c=>cams.find(x=>x.id===c.id)?.status!==c.status))return render()
 }).catch(fail)
},4000);
