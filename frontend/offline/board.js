import {api, escape as e} from './api.js';
import {money} from './payments.js';

const clock = new Intl.DateTimeFormat('uk-UA',{hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23'});
const time = date => clock.format(new Date(date));
const labels = {
  UNASSIGNED:'Камеру не призначено', REGISTER:'Готова до оплати', PAYING:'Перевірка обличчя',
  paid:'Оплачено', insufficient:'Недостатньо коштів', PAYMENT_FAILED:'Оплату не завершено',
  STANDBY:'Очікування', WAITING_FOR_IDENTIFIER:'Очікування людини'
};
const signals = {R:'Червоний',G:'Зелений',blink:'Блимає червоний','-':'Вимкнено'};
const tone = state => ['paid','ACCESS_GRANTED'].includes(state) ? 'yes' :
  ['ACCESS_DENIED','LIVENESS_FAILED','NOT_RECOGNIZED','VERIFICATION_FAILED','ERROR','insufficient','PAYMENT_FAILED'].includes(state) ? 'no' : '';
const cameraIcon = '<svg viewBox="0 0 24 24" aria-hidden="true"><rect x="2" y="5" width="14" height="14" rx="3"/><path d="m16 10 6-4v12l-6-4"/></svg>';

export function mountBoard(main,{laneLabels,fail,watchTiles,resetTiles}){
  const title = state => labels[state] || laneLabels[state] || 'Очікування';
  const detail = event => [event?.person,event?.amount && money(event.amount)].filter(Boolean).join(' · ');
  main.className='board';
  main.innerHTML=`<div class="bd-top">
    <h1>Стенд</h1><span class="bd-count">Підключення…</span>
    <span class="bd-usb"></span><time></time>
    <button class="bd-full" type="button"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 9V3h6m6 0h6v6M3 15v6h6m6 0h6v-6"/></svg><span>На весь екран</span></button>
  </div><div class="bd-grid">
    ${Array.from({length:5},(_,i)=>`<article class="bd-card">
      <div class="bd-video"></div>
      <div class="bd-head"><b>${i===4?'₴':'0'+(i+1)}</b><strong></strong><span></span></div>
      <div class="bd-foot"><div><strong></strong><small></small></div>
      <div class="bd-led" role="img"><i></i><i></i></div></div>
    </article>`).join('')}
    <section class="bd-events"><div><h2>Останні події</h2><span>За часом</span></div><ol></ol></section>
  </div>`;
  const get = sel => main.querySelector(sel);
  const cards = [...main.querySelectorAll('.bd-card')];
  const full = get('.bd-full');
  const fullscreen = () => {
    full.querySelector('span').textContent=document.fullscreenElement?'Вийти з повного екрана':'На весь екран';
  };
  document.addEventListener('fullscreenchange',fullscreen);
  full.onclick=async()=>{
    try{
      if(document.fullscreenElement)await document.exitFullscreen();
      else await main.requestFullscreen();
    }catch{full.querySelector('span').textContent='Натисніть F11'}
  };
  let timer,request,disposed=false,layout='',feed='';
  function update(data){
    const {slots,events,configured,connected}=data;
    cards[3].hidden=slots.length===4;
    get('.bd-count').textContent=`${data.demo?'Демо · ':''}Камери · ${slots.filter(c=>c.online).length} / ${slots.length}`;
    get('.bd-usb').textContent=connected?'ESP32 · підключено':configured?'ESP32 офлайн · попередній показ LED':'ESP32 · не налаштовано';
    get('.bd-usb').classList.toggle('ok',connected);
    get('.bd-top time').textContent=time(Date.now());
    const key=JSON.stringify(slots.map(s=>[s.id,s.online]));
    if(layout!==key)resetTiles();
    slots.forEach((s,i)=>{
      const cash=i===slots.length-1, card=cards[cash?4:i];
      const el=sel=>card.querySelector(sel);
      if(layout!==key){
        el('.bd-video').innerHTML=s.online?
          `<img data-camera="${e(s.id)}" alt="${e(s.name)}">`:
          `<div>${cameraIcon}${s.id?'Немає відео':'Немає камери'}</div>`;
      }
      el('.bd-head strong').textContent=s.name;
      el('.bd-head span').textContent=s.online?'ОНЛАЙН':s.id?'ОФЛАЙН':'ВІЛЬНО';
      card.classList.toggle('online',s.online);
      card.dataset.tone=tone(s.state);
      el('.bd-foot strong').textContent=title(s.state);
      const text=detail(s.last) || s.camera || (cash?'Камера каси':'Термінал '+(i+1));
      const small=el('.bd-foot small');
      if(cash && s.id){
        if(small.dataset.id!==s.id){
          small.dataset.id=s.id;
          small.innerHTML=`<a href="?checkout=${encodeURIComponent(s.id)}" target="_blank" rel="noopener">Відкрити касу ↗</a>`;
        }
        small.querySelector('a').textContent=detail(s.last)?text+' ↗':'Відкрити касу ↗';
      }else{
        delete small.dataset.id;
        small.textContent=text;
      }
      const led=el('.bd-led');
      led.dataset.signal=s.light;
      led.title=(connected?'Команда ESP32: ':configured?'Запланований сигнал: ':'Індикація: ')+signals[s.light];
      led.setAttribute('aria-label',led.title);
    });
    if(layout!==key){layout=key;watchTiles()}
    const changes=JSON.stringify(events);
    if(feed!==changes){
      feed=changes;
      get('.bd-events ol').innerHTML=events.map(r=>{
        const label=r.direction==='in'?'Вхід':r.direction==='out'?'Вихід':title(r.result);
        return `<li data-tone="${tone(r.result)}"><time>${e(time(r.created_at))}</time>
          <div><strong>${e(label)}</strong><small>${e(r.station||'Термінал')}</small></div>
          <span>${e(detail(r))}</span></li>`;
      }).join('')||'<li>Подій ще немає</li>';
    }
    main.classList.remove('lost');
  }
  async function poll(){
    if(disposed||document.hidden||request)return;
    request=new AbortController();
    const timeout=setTimeout(()=>request?.abort(),3000);
    try{
      const data=await api('/system/board','GET',undefined,request.signal);
      if(!disposed)update(data);
    }catch(err){
      if(disposed)return;
      if(err.status===401){fail(err);return}
      resetTiles();
      layout=feed='';
      get('.bd-count').textContent='Зв’язок втрачено · повторюємо…';
      get('.bd-usb').textContent='';
      get('.bd-top time').textContent='';
      main.classList.add('lost');
      get('.bd-events ol').innerHTML='';
    }finally{
      clearTimeout(timeout);
      request=null;
      if(!disposed&&!document.hidden)timer=setTimeout(poll,main.classList.contains('lost')?2000:500);
    }
  }
  const resume=()=>{clearTimeout(timer);if(!document.hidden)poll()};
  document.addEventListener('visibilitychange',resume);
  poll();
  return ()=>{
    disposed=true;
    clearTimeout(timer);
    request?.abort();
    document.removeEventListener('visibilitychange',resume);
    document.removeEventListener('fullscreenchange',fullscreen);
  };
}
