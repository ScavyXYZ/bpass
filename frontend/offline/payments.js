import {api, escape as e, options} from './api.js';

const currency = new Intl.NumberFormat('uk-UA', {style:'currency', currency:'UAH'});
export const money = minor => currency.format(minor / 100);
export const amountField = '<label>Сума, ₴<input name="amount" inputmode="decimal" placeholder="0,00" maxlength="9" required autocomplete="off"></label>';

export function amount(value) {
  const match = /^(\d{1,6})(?:[.,](\d{1,2}))?$/.exec(value.trim());
  const minor = match && Number(match[1])*100 + Number((match[2]||'').padEnd(2,'0'));
  if (!minor) throw Error('Введіть суму від 0,01 до 999 999,99 ₴');
  return minor;
}

export function topUp(member, dialog, toast) {
  const operation_id = crypto.randomUUID();
  dialog('Поповнити баланс', `<div><b>${e(member.name)}</b> · ${e(member.identifier)}
    <small>На рахунку ${money(member.balance)}</small></div>${amountField}`, async data => {
    const result = await api('/payments/credit/'+encodeURIComponent(member.id),'POST',{
      operation_id,amount:amount(data.get('amount'))
    });
    toast('Баланс після поповнення — '+money(result.balance));
  }, 'Поповнити');
}

const types = {paid:'Оплачено', credit:'Поповнення', insufficient:'Недостатньо коштів'};
async function ledger(container) {
  const rows = await api('/payments');
  container.innerHTML = rows.map(row => `<div class="entry">
    <div><b>${e(row.name || 'Профіль видалено')}</b> ${e(row.identifier)}
      <small>${new Date(row.created_at).toLocaleString('uk-UA')} · ${e(row.station || 'Адміністратор')}</small></div>
    <div class="${row.kind==='insufficient'?'out':'in'}">
      ${row.kind==='credit'?'+ ':row.kind==='paid'?'− ':''}${money(row.amount)}
      <small>${types[row.kind]}</small></div>
    </div>`).join('') || '<p class="muted">Операцій ще немає</p>';
}

export function checkout(container, cameras, demo, people, admin, fail, fixedStation) {
  const stations = cameras.filter(c=>c.checkout && c.enabled && (!fixedStation || fixedStation===c.id));
  if (fixedStation && !stations.length) {
    container.innerHTML='<div class="panel empty"><h2>Ця каса недоступна</h2><p>Перевірте призначення камери в консолі.</p><button data-a="cams">До камер</button></div>';
    return;
  }
  const buyers = people.filter(u=>u.face_pay && u.enrolled && u.active);
  const selected = new URLSearchParams(location.search).get('checkout') || sessionStorage.getItem('bpass.station');
  container.innerHTML = `${stations.length ? `<section class="panel register">
    <div class="register-view"><div class="bar"><label>Камера каси<select id="station">${options(stations,'name',selected)}</select></label>
    <button type="button" id="expand">На весь екран</button></div>
    <div id="checkout-video"></div></div>
    <form id="sale">
      <small>${demo?'Деморежим · зображення згенероване, реальна камера не використовується':'Оплата з внутрішнього балансу'}</small>
      ${demo?`<label>Демопрофіль<select required name="buyer">${options(buyers)||'<option value="">Немає профілів для оплати</option>'}</select></label>`:''}
      ${amountField}
      <p role="status" id="payment-result">Перевірте суму й подивіться в камеру перед оплатою.</p>
      <button class="primary" type="submit">Оплатити обличчям</button>
    </form></section>` : `<div class="panel empty"><h2>Підключіть камеру каси</h2>
    <p>У розділі «Камери» позначте «Камера каси» і ввімкніть камеру. На цій камері перевірка проходу вимкнеться.</p>
    <button type="button" data-a="cams">До камер</button></div>`}
    <div class="bar payments-head"><h2>Останні операції</h2><button id="update-payments">Оновити</button></div>
    <div id="ledger" class="panel"></div>`;
  const log = container.querySelector('#ledger');
  const update = () => !fixedStation && ledger(log).catch(fail);
  if (fixedStation) {
    log.hidden=true;
    container.querySelector('.payments-head').style.display='none';
  }
  container.querySelector('#update-payments').onclick = update;
  update();
  if (!stations.length) return;
  const station = container.querySelector('#station');
  const form = container.querySelector('#sale');
  const submit = form.querySelector('button');
  const result = form.querySelector('#payment-result');
  const input = form.elements.amount;
  const register = container.querySelector('.register');
  const expand = container.querySelector('#expand');
  expand.onclick = async () => {
    try {
      if (document.fullscreenElement) await document.exitFullscreen();
      else await register.requestFullscreen();
    } catch {result.textContent='Повноекранний режим недоступний'}
  };
  register.onfullscreenchange = () => {
    expand.textContent = document.fullscreenElement?'Згорнути':'На весь екран';
  };
  function video(){
    sessionStorage.setItem('bpass.station',station.value);
    container.querySelector('#checkout-video').innerHTML =
      `<img class="preview" alt="Камера недоступна" src="/api/cameras/${encodeURIComponent(station.value)}/stream">`;
  }
  station.onchange = video;
  video();
  let busy = false;
  let completed = false;
  let resetTimer;
  let pending;
  form.onsubmit = async ev => {
    ev.preventDefault();
    if (busy) return;
    if (completed) {
      clearTimeout(resetTimer);
      completed=false;
      input.disabled=false;
      input.value='';
      station.disabled=false;
      if(demo) form.elements.buyer.disabled=false;
      result.className='';
      result.textContent='Перевірте суму й подивіться в камеру перед оплатою.';
      submit.textContent='Оплатити обличчям';
      input.focus();
      return;
    }
    try {
      pending ??= {amount:amount(input.value),camera_id:station.value,operation_id:crypto.randomUUID(),
        ...(demo?{demo_user:form.elements.buyer.value}:{})};
    } catch(err){result.className='error';result.textContent=err.message;return}
    busy=true;
    submit.disabled=true;
    station.disabled=true;
    input.disabled=true;
    if(demo) form.elements.buyer.disabled=true;
    result.className='';
    result.textContent=demo?'Перевіряємо обличчя…':'Погляньте прямо, трохи поверніть голову вбік і знову подивіться прямо.';
    submit.textContent='Перевірка…';
    const abort = new AbortController();
    const cancel = () => abort.abort();
    const observer = new MutationObserver(()=>{if(!form.isConnected)cancel()});
    observer.observe(document.querySelector('#root'),{childList:true,subtree:true});
    window.addEventListener('pagehide',cancel,{once:true});
    try {
      const receipt = await api('/payments/charge','POST',pending,abort.signal);
      result.className = receipt.kind==='paid'?'in':'out';
      result.innerHTML = `<b>${types[receipt.kind]}</b><br>${e(receipt.name)} · ${money(receipt.amount)}
        <small>Залишок на рахунку ${money(receipt.balance)}</small>`;
      completed=true;
      pending=null;
      if (fixedStation) resetTimer=setTimeout(()=>{
        if (form.isConnected && completed) form.requestSubmit();
      },15000);
      if(form.isConnected)update();
    } catch(err) {
      if(err.name==='AbortError')return;
      result.className='error';
      if(err.status && err.status<500){
        result.textContent=err.message;
        pending=null;
        station.disabled=false;
        input.disabled=false;
        if(demo) form.elements.buyer.disabled=false;
        if(err.status===401)fail(err);
      } else {
        result.textContent='Немає підтвердження. Перевірте журнал або повторіть цей самий платіж.';
      }
    } finally {
      observer.disconnect();
      window.removeEventListener('pagehide',cancel);
      busy=false;
      submit.disabled=false;
      submit.textContent=completed?'Нова покупка':pending?'Повторити цей платіж':'Оплатити обличчям';
    }
  };
}
