import {
  api,
  escape as e,
  human,
  time,
  format as f,
  badge,
  options,
  terminal,
  sessionSummary,
} from './api.js';
import { icon } from './icons.js';

const root = document.querySelector('#root');
const modal = document.querySelector('#modal');
const pages = [
  ['Overview', 'overview'],
  ['Live Cameras', 'camera'],
  ['Access Points', 'door'],
  ['Users', 'users'],
  ['Enrollment', 'scan'],
  ['Permissions', 'shield'],
  ['Events', 'events'],
  ['Analytics', 'chart'],
  ['Hardware', 'hardware'],
  ['System Monitor', 'monitor'],
  ['Settings', 'settings'],
];
const state = {
  page: 'Live Cameras',
  cameras: [],
  users: [],
  points: [],
  events: [],
  stats: {},
  system: {},
  mode: 'demo',
  columns: 2,
  cameraSearch: '',
  status: '',
  eventPage: 1,
  eventTotal: 0,
  eventFilters: {},
  order: JSON.parse(localStorage.getItem('camera-order') || '[]'),
  account: null,
  refreshing: false,
  socket: null,
};
let toastTimer,
  refreshTimer,
  socketTimer,
  loadPromise,
  disposed = false;
document.documentElement.dataset.theme = localStorage.getItem('theme') || 'dark';
const canOperate = () => ['admin', 'operator'].includes(state.account?.role_id);
const isAdmin = () => state.account?.role_id === 'admin';
const btn = (text, action, id = '', cls = '', symbol = '') =>
  `<button type="button" class="${cls}" data-action="${action}" data-id="${e(id)}">${symbol ? icon(symbol) : ''}${text}</button>`;
function toast(message) {
  const el = document.querySelector('#toast');
  el.textContent = message;
  el.style.display = 'block';
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (el.style.display = 'none'), 6000);
}
function error(message) {
  const el = modal.open ? modal.querySelector('.error-text') : document.querySelector('.error-text');
  if (el) el.textContent = message;
  else toast(message);
}
function dialog(title, body, onSubmit) {
  modal.innerHTML = `<header><h2 id="dialog-title">${e(title)}</h2><button type="button" data-action="close" aria-label="Close dialog">${icon('close')}</button></header><form>${body}<p class="error-text" role="alert"></p></form>`;
  modal.querySelector('form').onsubmit = async (event) => {
    event.preventDefault();
    const button = event.submitter;
    if (button) button.disabled = true;
    try {
      await onSubmit(new FormData(event.target), event.target);
    } catch (err) {
      error(err.message);
    } finally {
      if (button) button.disabled = false;
    }
  };
  if (!modal.open) modal.showModal();
}
const field = (label, name, value = '', type = 'text', extra = '') =>
  `<label>${e(label)}<input name="${name}" type="${type}" value="${e(value)}" ${extra}></label>`;
const select = (label, name, content) =>
  `<label>${e(label)}<select aria-label="${e(label)}" name="${name}">${content}</select></label>`;
const submit = (label = 'Save changes') =>
  `<div class="actions"><button type="button" data-action="close">Cancel</button><button class="primary" type="submit">${e(label)}</button></div>`;
function shell() {
  root.innerHTML = `<div class="shell"><aside class="sidebar"><div class="brand"><span class="mark">b</span>bpass<span class="badge">LOCAL</span></div><div class="eyebrow">Workspace</div><nav class="nav" aria-label="Main navigation">${pages.map(([name, symbol]) => `<button data-action="navigate" data-id="${name}" class="${state.page === name ? 'active' : ''}">${icon(symbol)}${name}</button>`).join('')}</nav><div class="sidebar-bottom"><p class="connection"><span class="dot online" id="connection-dot"></span><span id="connection-text">Local system connected</span></p><div class="muted">bpass Community · v0.1.0<br>On-device processing</div></div></aside><main><header class="topbar"><div class="breadcrumb">Innovation campus <span>/</span> <strong id="breadcrumb-page">${e(state.page)}</strong></div><div class="top-actions"><span class="mode">${state.mode === 'demo' ? 'DEMO · SIMULATED' : 'PRODUCTION'}</span><span class="clock mono">${new Date().toLocaleDateString()}</span><button data-action="theme" aria-label="Toggle color theme">${icon('sun')}</button><span class="avatar" title="${e(state.account.name)}">${e(
    state.account.name
      .split(' ')
      .map((s) => s[0])
      .slice(0, 2)
      .join(''),
  )}</span><button data-action="logout" aria-label="Sign out">${icon('logout')}</button></div></header><section class="content" id="content"></section></main></div>`;
  renderPage();
}
async function login() {
  clearInterval(refreshTimer);
  clearTimeout(socketTimer);
  state.socket?.close();
  state.account = null;
  const health = await fetch('/health')
    .then((r) => r.json())
    .catch(() => ({ mode: 'production' }));
  state.mode = health.mode;
  root.innerHTML = `<div class="login"><section class="panel login-box"><div class="brand"><span class="mark">b</span>bpass</div><h1>Operations console</h1><p class="muted">Secure local access. One workspace for every entrance.</p><span class="mode">${health.mode === 'demo' ? 'DEMO · SYNTHETIC DATA' : 'PRODUCTION · LOCAL ONLY'}</span><form id="login-form">${field('Identifier', 'identifier', health.mode === 'demo' ? 'admin' : '', 'text', 'required autocomplete="username"')}${field('Password', 'password', health.mode === 'demo' ? 'FacePass-Demo-2026!' : '', 'password', 'required autocomplete="current-password"')}<p class="error-text" role="alert"></p><button class="primary" type="submit">Sign in to workspace</button></form><p class="muted">${health.mode === 'demo' ? 'Demo credentials are prefilled. No real biometric data is required.' : 'Use the administrator credentials configured during installation.'}</p></section></div>`;
  document.querySelector('#login-form').onsubmit = async (event) => {
    event.preventDefault();
    const data = new FormData(event.target);
    try {
      state.account = await api('/auth/login', 'POST', Object.fromEntries(data));
      await boot();
    } catch (err) {
      error(err.message);
    }
  };
}
async function boot() {
  await load();
  shell();
  connect();
  clearInterval(refreshTimer);
  refreshTimer = setInterval(async () => {
    try {
      await load();
      updateLive();
    } catch (err) {
      if (err.status === 401) await login();
      else connection(false);
    }
  }, 3000);
}
async function load() {
  if (loadPromise) return loadPromise;
  loadPromise = (async () => {
    const [cameras, users, points, events, stats, system] = await Promise.all([
      api('/cameras'),
      api('/users'),
      api('/access-points'),
      api('/events?limit=8'),
      api('/statistics'),
      api('/system'),
    ]);
    Object.assign(state, { cameras, users, points, events: events.items, stats, system, mode: system.mode });
  })();
  try {
    await loadPromise;
  } finally {
    loadPromise = null;
  }
}
function connection(ok) {
  const dot = document.querySelector('#connection-dot'),
    text = document.querySelector('#connection-text');
  if (dot) dot.classList.toggle('online', ok);
  if (text) text.textContent = ok ? 'Local system connected' : 'Reconnecting to backend…';
}
function connect() {
  state.socket?.close();
  const socket = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/api/ws`);
  state.socket = socket;
  socket.onopen = () => connection(true);
  socket.onmessage = (event) => {
    const message = JSON.parse(event.data);
    if (message.type === 'telemetry') {
      Object.assign(state.system, message.data);
      state.cameras = message.data.cameras;
      state.points = message.data.hardware;
      updateLive();
    }
    if (message.type === 'access_event') {
      toast(`${human(message.data.result)} · ${message.data.reason}`);
      load()
        .then(updateLive)
        .catch(() => {});
    }
    if (message.type === 'verification') {
      const el = document.querySelector('#session-progress');
      if (el && el.dataset.session === message.data.id)
        el.textContent = `${human(message.data.state)} · ${message.data.reason}`;
    }
  };
  socket.onclose = () => {
    connection(false);
    if (state.account && !disposed) socketTimer = setTimeout(connect, 3000);
  };
}
function headline(title, subtitle, actions = '') {
  return `<div class="page-head"><div><h1>${title}</h1><p>${subtitle}</p></div><div class="actions">${actions}</div></div>`;
}
function stats() {
  const online = state.cameras.filter((c) => c.status === 'ONLINE').length;
  return `<div class="stats"><div class="stat"><div class="stat-label">ONLINE CAMERAS ${icon('camera')}</div><div class="stat-value">${online}<span class="muted" style="font-size:16px"> / ${state.cameras.length}</span></div><div class="stat-foot"><span class="green">${online} connected</span> · ${state.cameras.length - online} offline / disabled</div></div><div class="stat"><div class="stat-label">ACCESS POINTS ${icon('door')}</div><div class="stat-value">${f(state.stats.active_points || 0)}</div><div class="stat-foot">Independent access policies</div></div><div class="stat"><div class="stat-label">REGISTERED USERS ${icon('users')}</div><div class="stat-value">${f(state.stats.users || 0)}</div><div class="stat-foot">${state.users.filter((u) => u.enrolled).length} enrolled with consent</div></div><div class="stat"><div class="stat-label">ACCESS EVENTS ${icon('events')}</div><div class="stat-value">${f(state.stats.events?.total || 0)}</div><div class="stat-foot">${f(state.stats.events?.granted || 0)} granted · retained history</div></div></div>`;
}
function meter(label, value, text) {
  return `<div class="meter"><div class="meter-label"><span>${e(label)}</span><span>${e(text ?? `${f(value)}%`)}</span></div><div class="meter-track"><div class="meter-fill" style="width:${Math.min(100, Math.max(0, Number(value) || 0))}%"></div></div></div>`;
}
function performance() {
  const s = state.system;
  return `${meter('CPU utilization', s.cpu_percent)}${meter('System memory', s.ram_percent, `${f(s.ram_used_mb / 1024)} / ${f(s.ram_total_mb / 1024)} GB`)}${meter('GPU utilization', s.gpu?.utilization, s.gpu?.available ? `${f(s.gpu.utilization)}%` : 'Unavailable')}${meter('VRAM', (s.gpu?.vram_used_mb / s.gpu?.vram_total_mb) * 100, s.gpu?.available ? `${f(s.gpu.vram_used_mb)} MB` : 'Unavailable')}<div class="status-row"><span class="muted">Inference provider</span><span class="mono">${e(state.mode === 'demo' ? 'SIMULATED' : s.inference_provider)}</span></div><div class="status-row"><span class="muted">Active sessions</span><span>${s.active_sessions || 0}</span></div>`;
}
function eventFeed() {
  return state.events.length
    ? state.events
        .slice(0, 5)
        .map(
          (item) =>
            `<div class="event-item"><div class="event-time"><span>${e(item.point_name || item.access_point_id)}</span><time>${time(item.created_at)}</time></div><strong>${e(item.user_name || 'Deleted profile')}</strong><span class="result ${item.result === 'ACCESS_GRANTED' ? 'green' : 'red'}">${e(human(item.result))}</span> <span class="muted">· ${e(item.method)}${item.simulated ? ' · simulated' : ''}</span></div>`,
        )
        .join('')
    : '<div class="empty">No access events yet.<br>Start a verification or unlock a virtual door.</div>';
}
function cameraCard(camera) {
  const online = camera.status === 'ONLINE',
    point = state.points.find((p) => p.id === camera.access_point_id);
  return `<article class="camera" data-camera="${e(camera.id)}" draggable="true"><div class="camera-head"><span class="camera-name"><span class="dot ${online ? 'online' : ''}"></span>${e(camera.name)}</span><span data-field="status">${badge(camera.status)}</span></div><div class="video-wrap">${online ? `<img alt="${e(camera.name)} live video${state.mode === 'demo' ? ' · synthetic scene' : ''}" src="/api/cameras/${encodeURIComponent(camera.id)}/snapshot">` : `<div class="camera-offline">${icon('camera')}<span>${e(human(camera.status))}</span><small>${e(camera.error || 'Stream paused')}</small></div>`}<div class="video-overlay"><span class="mono">${e(camera.id.slice(0, 12).toUpperCase())}</span><span>${state.mode === 'demo' ? 'SYNTHETIC' : 'LOCAL'}</span></div><div class="camera-controls"><a style="background:#101e30;color:white;padding:8px;border-radius:8px;text-decoration:none;font-size:13px" target="_blank" rel="noopener" href="/console/terminal.html?camera=${encodeURIComponent(camera.id)}">Термінал</a>${btn('', 'fullscreen', camera.id, '', 'full').replace('<button ', '<button aria-label="Fullscreen camera" ')}${canOperate() ? btn('', 'reconnect', camera.id, '', 'refresh').replace('<button ', '<button aria-label="Reconnect camera" ') : ''}${isAdmin() ? btn('', 'edit-camera', camera.id, '', 'settings').replace('<button ', '<button aria-label="Edit camera" ') : ''}</div></div><div class="camera-footer"><span data-field="fps" class="mono">${f(camera.capture_fps_actual)} FPS <span class="muted">/ ML ${f(camera.inference_fps_actual)} FPS</span></span><span data-field="door">${e(point?.name || 'Unassigned')} · ${e(human(point?.state || 'UNKNOWN'))}</span></div><div class="camera-state" data-field="verification">${e(human(camera.verification_state))}</div></article>`;
}
function sortedCameras() {
  return [...state.cameras]
    .filter(
      (c) =>
        (!state.status || c.status === state.status) &&
        c.name.toLowerCase().includes(state.cameraSearch.toLowerCase()),
    )
    .sort((a, b) => {
      const ai = state.order.indexOf(a.id),
        bi = state.order.indexOf(b.id);
      return (ai < 0 ? 999 : ai) - (bi < 0 ? 999 : bi);
    })
    .slice(0, state.columns ** 2);
}
function wirePreviews() {
  for (const img of document.querySelectorAll('.camera img')) {
    if (img.dataset.wired) continue;
    img.dataset.wired = 'true';
    let timer;
    const next = (delay) => {
      clearTimeout(timer);
      timer = setTimeout(() => {
        if (!img.isConnected) return;
        const id = img.closest('[data-camera]')?.dataset.camera;
        if (id) img.src = `/api/cameras/${encodeURIComponent(id)}/snapshot?t=${Date.now()}`;
      }, delay);
    };
    img.onload = () => next(100);
    img.onerror = () => next(1200);
    next(100);
  }
}
function renderGrid() {
  const el = document.querySelector('#camera-grid');
  if (!el) return;
  el.style.gridTemplateColumns = `repeat(${state.columns},minmax(0,1fr))`;
  el.innerHTML =
    sortedCameras().map(cameraCard).join('') ||
    '<div class="empty">No matching cameras. Add a source or change the filter.</div>';
  wireDrag();
}
function wireDrag() {
  wirePreviews();
  let dragged;
  document.querySelectorAll('[data-camera]').forEach((card) => {
    card.ondragstart = (event) => {
      dragged = card.dataset.camera;
      event.dataTransfer.setData('text/plain', dragged);
    };
    card.ondragover = (event) => event.preventDefault();
    card.ondrop = (event) => {
      event.preventDefault();
      const ids = sortedCameras().map((c) => c.id),
        target = card.dataset.camera;
      const a = ids.indexOf(dragged),
        b = ids.indexOf(target);
      if (a < 0 || b < 0) return;
      [ids[a], ids[b]] = [ids[b], ids[a]];
      state.order = ids;
      localStorage.setItem('camera-order', JSON.stringify(ids));
      renderGrid();
    };
  });
}
function livePage() {
  return (
    headline(
      'Live cameras',
      'A real-time view of your access points. Verification runs only during initiated sessions.',
      `${canOperate() ? btn('Start verification', 'verify', '', '', 'scan') : ''}${isAdmin() ? btn('Add camera', 'add-camera', '', 'primary', 'plus') : ''}`,
    ) +
    `<div id="stats">${stats()}</div><div class="toolbar"><div class="toolbar-left"><input class="search" id="camera-search" aria-label="Search cameras" placeholder="Search cameras…" value="${e(state.cameraSearch)}"><select id="camera-filter" aria-label="Filter camera connection status"><option value="">All statuses</option>${['ONLINE', 'OFFLINE', 'CONNECTING', 'RECONNECTING', 'ERROR', 'DISABLED'].map((s) => `<option ${state.status === s ? 'selected' : ''}>${s}</option>`).join('')}</select>${btn('Manage sources', 'manage-cameras')}</div><div class="segmented" aria-label="Camera grid layout">${[1, 2, 3, 4].map((n) => btn(`${n} × ${n}`, 'grid', n, state.columns === n ? 'active' : '')).join('')}</div></div><div class="workspace"><div id="camera-grid" class="camera-grid"></div><aside class="rail"><section class="panel"><div class="panel-title">Recent activity <span class="pulse-label green"><span class="dot online"></span>LIVE</span></div><div id="event-feed">${eventFeed()}</div><div class="panel-body">${btn('View all events', 'navigate', 'Events')}</div></section><section class="panel"><div class="panel-title">System performance ${icon('monitor')}</div><div id="performance" class="panel-body">${performance()}</div></section></aside></div><div class="footer-line"><span class="pulse-label"><span class="dot online"></span>Local processing · No cloud biometrics · ${state.mode === 'demo' ? 'All identities and verification results simulated' : 'Consent-based 1:1 verification'}</span><span>Drag cameras to reorder · Keyboard alternative: select 1 × 1 and use search</span></div>`
  );
}
function lineChart(history, key = 'cpu', label = 'CPU utilization (%)') {
  const values = history.map((p) => Number(p[key]) || 0),
    max = key === 'cpu' ? 100 : Math.max(1, ...values);
  const points = values
    .map((v, i) => `${30 + (i / Math.max(1, values.length - 1)) * 560},${125 - (v / max) * 100}`)
    .join(' ');
  return `<svg class="chart" viewBox="0 0 620 160" role="img" aria-label="${e(label)}: ${values.length} measured samples"><title>${e(label)} · measured backend samples</title>${[25, 75, 125].map((y) => `<line x1="30" x2="590" y1="${y}" y2="${y}"/>`).join('')}<text x="3" y="30">${f(max)}</text><text x="12" y="130">0</text><polyline points="${points}"/><text x="30" y="155">Earlier</text><text x="550" y="155">Now</text></svg>`;
}
function overview() {
  return (
    headline('Workspace overview', 'Local access operations, system health and retained activity.') +
    `<div id="stats">${stats()}</div><div class="two-columns"><section class="panel"><div class="panel-title">CPU utilization · measured</div><div id="chart">${lineChart(state.system.history || [])}</div></section><section class="panel"><div class="panel-title">System health</div><div class="panel-body" id="performance">${performance()}</div></section><section class="panel"><div class="panel-title">Recent access events</div><div id="event-feed">${eventFeed()}</div></section><section class="panel"><div class="panel-title">Privacy controls</div><div class="panel-body"><p class="muted">Verification compares one claimed identity. No background identification, cross-camera tracking or video recording.</p><div class="status-row"><span>Biometric consent</span><span class="green">Required</span></div><div class="status-row"><span>Raw face storage</span><span>Disabled</span></div><div class="status-row"><span>Production liveness</span><span>Unknown → deny</span></div></div></section></div>`
  );
}
function table(headers, rows) {
  return `<section class="panel table-wrap"><table class="data-table"><thead><tr>${headers.map((h) => `<th scope="col">${h}</th>`).join('')}</tr></thead><tbody>${rows.join('') || `<tr><td colspan="${headers.length}"><div class="empty">No records found.</div></td></tr>`}</tbody></table></section>`;
}
function userPage() {
  return (
    headline(
      'Users',
      'Manage profiles, console roles and voluntary biometric enrollment.',
      isAdmin() ? btn('Add user', 'add-user', '', 'primary', 'plus') : '',
    ) +
    `<div class="toolbar"><input class="search" id="user-search" aria-label="Search users" placeholder="Search name or identifier…"><select id="user-role" aria-label="Filter user role"><option value="">All roles</option>${['admin', 'operator', 'viewer', 'member'].map((r) => `<option>${r}</option>`).join('')}</select></div><div id="user-table">${userTable()}</div>`
  );
}
function userTable(search = '', role = '') {
  return table(
    ['Name / identifier', 'Role', 'Biometrics', 'Consent', 'Status', 'Actions'],
    state.users
      .filter(
        (u) =>
          (u.name + ' ' + u.identifier).toLowerCase().includes(search.toLowerCase()) &&
          (!role || u.role_id === role),
      )
      .map(
        (u) =>
          `<tr><td><strong>${e(u.name)}</strong><br><small class="mono">${e(u.identifier)}</small></td><td>${e(human(u.role_id))}</td><td>${u.enrolled ? 'Enrolled' : 'Not enrolled'}</td><td>${u.consent ? 'Granted' : 'Not granted'}</td><td>${u.active ? 'Active' : 'Disabled'}</td><td><div class="actions">${isAdmin() ? btn('Edit', 'edit-user', u.id) : ''}${canOperate() ? btn(u.enrolled ? 'Re-enroll' : 'Enroll', 'enroll', u.id) : ''}${u.consent && canOperate() ? btn('Revoke consent', 'revoke', u.id, 'danger') : ''}${isAdmin() && u.id !== state.account.id ? btn('Delete', 'delete-user', u.id, 'danger') : ''}</div></td></tr>`,
      ),
  );
}
function doors() {
  return (
    headline(
      state.page,
      state.page === 'Hardware'
        ? 'Virtual door actuators. Real ESP32 adapter and firmware are supplied separately.'
        : 'Each entrance has an independent access policy.',
      isAdmin() ? btn('Add access point', 'add-point', '', 'primary', 'plus') : '',
    ) + `<div id="door-cards" class="cards">${doorCards()}</div>`
  );
}
function doorCards() {
  return (
    state.points
      .map(
        (p) =>
          `<section class="panel door"><span class="badge">${e((p.kind || 'mock').toUpperCase())} CONTROLLER</span><h3 style="margin-top:16px">${e(p.name)}</h3><div class="door-graphic"><div class="door-shape ${e(p.state)}" aria-label="Virtual door ${e(p.state)}"></div></div><div class="status-row"><span>Door state</span><strong class="${p.state === 'UNLOCKED' ? 'green' : 'muted'}">${e(p.state)}</strong></div><div class="status-row"><span>Access point</span><span>${p.enabled ? 'Enabled' : 'Disabled'}</span></div><div class="status-row"><span>Connection</span><span class="green">Virtual · connected</span></div><div class="status-row"><span>Auto-lock</span><span>${f(p.remaining_seconds || p.unlock_seconds)} s</span></div>${isAdmin() ? `<div class="actions" style="margin-top:16px">${btn('Manual unlock', 'unlock', p.id, 'primary', 'door')}${btn('Edit', 'edit-point', p.id)}</div>` : ''}</section>`,
      )
      .join('') || '<div class="empty">No access points. Add an entrance to continue.</div>'
  );
}
async function renderPermissions() {
  const data = await api('/permissions');
  if (state.page !== 'Permissions') return;
  document.querySelector('#permissions-table').innerHTML = table(
    ['Subject', 'Access point', 'Validity (UTC)', 'Schedule', 'Actions'],
    data.map(
      (p) =>
        `<tr><td>${e(p.user_name || p.group_id)}</td><td>${e(p.point_name)}</td><td>${p.valid_from ? e(new Date(p.valid_from).toISOString()) : 'Immediately'}<br><small>${p.expires_at ? e(new Date(p.expires_at).toISOString()) : 'No expiration'}</small></td><td>${e(p.schedule_id || 'Any time')}</td><td>${isAdmin() ? btn('Revoke', 'delete-permission', p.id, 'danger') : ''}</td></tr>`,
    ),
  );
}
function eventParams() {
  const p = new URLSearchParams({ ...state.eventFilters, page: String(state.eventPage), limit: '25' });
  return p.toString();
}
async function renderEvents() {
  const data = await api(`/events?${eventParams()}`);
  if (state.page !== 'Events') return;
  state.eventTotal = data.total;
  document.querySelector('#events-table').innerHTML = table(
    ['Time (local)', 'User', 'Access point', 'Camera', 'Result', 'Method'],
    data.items.map(
      (v) =>
        `<tr><td>${e(new Date(v.created_at).toLocaleString())}</td><td>${e(v.user_name || 'Deleted profile')}</td><td>${e(v.point_name)}</td><td class="mono">${e(v.camera_id || '—')}</td><td>${badge(v.result)}</td><td>${e(v.method)}${v.simulated ? ' · simulated' : ''}</td></tr>`,
    ),
  );
  document.querySelector('#event-count').textContent = `Page ${state.eventPage} · ${data.total} events`;
  document.querySelector('[data-action=previous]').disabled = state.eventPage === 1;
  document.querySelector('[data-action=next]').disabled = state.eventPage * 25 >= data.total;
}
function eventsPage() {
  return (
    headline(
      'Access events',
      'Auditable access decisions with filters and CSV export.',
      canOperate()
        ? `<a href="/api/events/export?${eventParams()}" id="csv-link"><button>Export CSV</button></a>`
        : '',
    ) +
    `<form id="event-filter-form" class="toolbar"><div class="toolbar-left"><label><small>Camera</small><br><select name="camera_id"><option value="">All cameras</option>${options(state.cameras)}</select></label><label><small>Access point</small><br><select name="access_point_id"><option value="">All entrances</option>${options(state.points)}</select></label><label><small>Result</small><br><select name="result"><option value="">All results</option>${['ACCESS_GRANTED', 'ACCESS_DENIED', 'LIVENESS_FAILED', 'VERIFICATION_FAILED', 'ERROR'].map((v) => `<option value="${v}">${human(v)}</option>`).join('')}</select></label><label><small>Since (local)</small><br><input type="datetime-local" name="since"></label><label><small>Until (local)</small><br><input type="datetime-local" name="until"></label><button type="submit">Apply filters</button></div></form><div id="events-table"></div><div class="pagination"><small id="event-count"></small><div class="actions">${btn('Previous', 'previous')}${btn('Next', 'next')}</div></div>`
  );
}
function monitor() {
  const s = state.system;
  return (
    headline(
      'System monitor',
      'Measured utilization and per-camera pipeline health. No simulated performance metrics.',
    ) +
    `<div class="two-columns"><section class="panel"><div class="panel-title">Resource utilization</div><div class="panel-body" id="performance">${performance()}</div></section><section class="panel"><div class="panel-title">CPU history</div><div id="chart">${lineChart(s.history || [])}</div></section></div><div id="monitor-table" style="margin-top:20px">${monitorTable()}</div><div class="notice" style="margin-top:20px">Backend uptime: <strong id="uptime">${f(s.uptime_seconds)} s</strong> · Process RSS: ${f(s.process_ram_mb)} MB · Latest end-to-end verification: ${f(s.end_to_end_latency_ms)} ms. Demo inference latency measures the simulator only.</div>`
  );
}
function monitorTable() {
  return table(
    ['Camera', 'Status', 'Capture FPS', 'Inference FPS', 'Latency', 'Buffer', 'Dropped / skipped', 'Errors'],
    state.cameras.map(
      (c) =>
        `<tr><td>${e(c.name)}</td><td>${badge(c.status)}</td><td>${f(c.capture_fps_actual)}</td><td>${f(c.inference_fps_actual)}</td><td>${f(c.inference_latency_ms)} ms</td><td>${c.queue_size} / 1</td><td>${c.dropped_frames}</td><td>${c.errors}</td></tr>`,
    ),
  );
}
function renderPage() {
  const el = document.querySelector('#content');
  if (!el) return;
  document.querySelector('#breadcrumb-page').textContent = state.page;
  document
    .querySelectorAll('[data-action=navigate]')
    .forEach((b) => b.classList.toggle('active', b.dataset.id === state.page));
  switch (state.page) {
    case 'Live Cameras':
      el.innerHTML = livePage();
      renderGrid();
      document.querySelector('#camera-search').oninput = (event) => {
        state.cameraSearch = event.target.value;
        renderGrid();
      };
      document.querySelector('#camera-filter').onchange = (event) => {
        state.status = event.target.value;
        renderGrid();
      };
      break;
    case 'Overview':
      el.innerHTML = overview();
      break;
    case 'Users':
      el.innerHTML = userPage();
      for (const id of ['user-search', 'user-role'])
        document.getElementById(id).oninput = () =>
          (document.querySelector('#user-table').innerHTML = userTable(
            document.querySelector('#user-search').value,
            document.querySelector('#user-role').value,
          ));
      break;
    case 'Access Points':
    case 'Hardware':
      el.innerHTML = doors();
      break;
    case 'Enrollment':
      el.innerHTML =
        headline('Voluntary enrollment', 'Create a protected template from three quality-checked samples.') +
        `<div class="notice"><strong>Consent comes first.</strong> Enrollment stores an encrypted face template only. Temporary images remain in memory. Consent can be revoked at any time from Users.<br>${state.mode === 'demo' ? 'Demo mode creates deterministic fictional templates; no actual face processing occurs.' : 'Production requires YuNet/SFace enrollment. Face unlock needs three consecutive LIVE matches plus a current access permission.'}</div>` +
        table(
          ['User', 'Identifier', 'Enrollment', 'Actions'],
          state.users
            .filter((u) => u.role_id === 'member')
            .map(
              (u) =>
                `<tr><td>${e(u.name)}</td><td>${e(u.identifier)}</td><td>${u.enrolled ? 'Enrolled' : 'Not enrolled'}</td><td>${canOperate() ? btn('Open enrollment wizard', 'enroll', u.id, 'primary') : ''}</td></tr>`,
            ),
        );
      break;
    case 'Permissions':
      el.innerHTML =
        headline(
          'Access permissions',
          'Explicit permissions, group grants and UTC schedules. Revocations apply to the next decision.',
          isAdmin() ? btn('Grant access', 'add-permission', '', 'primary', 'plus') : '',
        ) + '<div id="permissions-table"></div>';
      renderPermissions().catch((err) => toast(err.message));
      break;
    case 'Events':
      el.innerHTML = eventsPage();
      document.querySelector('#event-filter-form').onsubmit = (event) => {
        event.preventDefault();
        const filters = Object.fromEntries(new FormData(event.target));
        for (const key of ['since', 'until'])
          if (filters[key]) filters[key] = new Date(filters[key]).toISOString();
        state.eventFilters = filters;
        state.eventPage = 1;
        const link = document.querySelector('#csv-link');
        if (link) link.href = '/api/events/export?' + eventParams();
        renderEvents().catch((err) => toast(err.message));
      };
      renderEvents().catch((err) => toast(err.message));
      break;
    case 'System Monitor':
      el.innerHTML = monitor();
      break;
    case 'Analytics':
      el.innerHTML =
        headline('Operational analytics', 'Measured backend history and retained access event aggregates.') +
        `<div id="stats">${stats()}</div><div class="two-columns"><section class="panel"><div class="panel-title">CPU utilization (%)</div><div id="chart">${lineChart(state.system.history || [])}</div></section><section class="panel"><div class="panel-title">Inference latency (ms) · ${state.mode === 'demo' ? 'simulator' : 'model'}</div>${lineChart(state.system.history || [], 'latency_ms', 'Inference latency (ms)')}</section></div><div style="margin-top:20px">${table(
          ['Hour (UTC)', 'Decisions', 'Granted', 'Denied'],
          (state.stats.hourly || []).map(
            (h) =>
              `<tr><td>${e(h.hour)}:00</td><td>${h.count}</td><td>${h.granted}</td><td>${h.count - h.granted}</td></tr>`,
          ),
        )}</div>`;
      break;
    case 'Settings':
      el.innerHTML =
        headline('Workspace settings', 'Local configuration, retention and deployment readiness.') +
        `<div class="notice"><strong>${state.mode === 'demo' ? 'Demo workspace' : 'Production workspace'}.</strong> Mode changes require a backend restart. Demo and production use separate database and encryption key directories.</div>${isAdmin() ? '<section class="panel"><div class="panel-title">Data retention</div><div class="panel-body"><form id="settings-form"><label>Retain access, session and system events for <input aria-label="Retention days" type="number" name="retention_days" min="1" max="3650" required disabled> days</label><button type="submit" class="primary" disabled>Save retention policy</button></form></div></section>' : '<p class="muted">Administrator role required to edit workspace settings.</p>'}<div class="notice" style="margin-top:20px">Model readiness: ${state.system.vision_ready ? 'Loaded' : e(state.system.vision_error)}<br>Hardware: mock controller · Production PAD: ${state.system.liveness?.available ? 'MiniFASNet ready (3 LIVE matches required)' : 'Unavailable ? face unlock blocked'} · API docs: <a href="/docs" target="_blank" rel="noopener">OpenAPI documentation</a></div>`;
      if (isAdmin()) {
        api('/settings')
          .then((v) => {
            const input = document.querySelector('[name=retention_days]');
            if (input) {
              input.value = v.retention_days;
              input.disabled = false;
              const save = document.querySelector('#settings-form button[type=submit]');
              if (save) save.disabled = false;
            }
          })
          .catch((err) => toast(err.message));
        document.querySelector('#settings-form').onsubmit = async (event) => {
          event.preventDefault();
          try {
            await api('/settings', 'PUT', {
              retention_days: Number(new FormData(event.target).get('retention_days')),
            });
            toast('Retention policy saved');
          } catch (err) {
            toast(err.message);
          }
        };
      }
      break;
  }
}
function updateLive() {
  if (!state.account) return;
  const statsEl = document.querySelector('#stats');
  if (statsEl) statsEl.innerHTML = stats();
  const feed = document.querySelector('#event-feed');
  if (feed) feed.innerHTML = eventFeed();
  const perf = document.querySelector('#performance');
  if (perf) perf.innerHTML = performance();
  const chart = document.querySelector('#chart');
  if (chart) chart.innerHTML = lineChart(state.system.history || []);
  const monitorEl = document.querySelector('#monitor-table');
  if (monitorEl) monitorEl.innerHTML = monitorTable();
  const uptime = document.querySelector('#uptime');
  if (uptime) uptime.textContent = `${f(state.system.uptime_seconds)} s`;
  const cards = document.querySelector('#door-cards');
  if (cards) cards.innerHTML = doorCards();
  if (state.page === 'Live Cameras') {
    const expected = sortedCameras();
    const current = [...document.querySelectorAll('[data-camera]')];
    if (
      current.length !== expected.length ||
      current.some((card, i) => card.dataset.camera !== expected[i].id)
    ) {
      renderGrid();
      return;
    }
    for (const card of current) {
      const c = state.cameras.find((c) => c.id === card.dataset.camera);
      if (!c) continue;
      const online = c.status === 'ONLINE',
        hasImage = !!card.querySelector('img');
      if (online !== hasImage) {
        const replacement = document.createElement('div');
        replacement.innerHTML = cameraCard(c);
        card.replaceWith(replacement.firstElementChild);
        wireDrag();
        continue;
      }
      card.querySelector('[data-field=status]').innerHTML = badge(c.status);
      card.querySelector('[data-field=fps]').textContent =
        `${f(c.capture_fps_actual)} FPS / ML ${f(c.inference_fps_actual)} FPS`;
      card.querySelector('[data-field=verification]').textContent = human(c.verification_state);
      const point = state.points.find((p) => p.id === c.access_point_id);
      card.querySelector('[data-field=door]').textContent =
        `${point?.name || 'Unassigned'} · ${human(point?.state || 'UNKNOWN')}`;
    }
  }
}
async function reloadPage() {
  if (loadPromise) await loadPromise;
  await load();
  renderPage();
}
async function pollSession(id) {
  for (let i = 0; i < 170; i++) {
    if (!modal.open) return null;
    const row = await api(`/verification/${id}`);
    const el = document.querySelector('#session-progress');
    if (el) el.textContent = sessionSummary(row);
    if (terminal(row)) return row;
    await new Promise((r) => setTimeout(r, 120));
  }
  throw new Error('Session polling timed out');
}
function cameraForm(id) {
  const c = state.cameras.find((c) => c.id === id) || {
    name: '',
    source_type: state.mode === 'demo' ? 'synthetic' : 'usb',
    source: state.mode === 'demo' ? '5' : '0',
    width: 1280,
    height: 720,
    capture_fps: 20,
    inference_fps: 8,
    priority: 1,
    reconnect_timeout: 3,
    enabled: true,
  };
  dialog(
    id ? 'Edit camera' : 'Add camera',
    `${field('Camera name', 'name', c.name, 'text', 'required maxlength="80"')}<div class="form-grid">${select(
      'Source type',
      'source_type',
      ['synthetic', 'usb', 'virtual', 'rtsp', 'http', 'file']
        .filter((v) => state.mode === 'demo' || v !== 'synthetic')
        .map((v) => `<option ${v === c.source_type ? 'selected' : ''}>${v}</option>`)
        .join(''),
    )}${field('Address / device index / seed', 'source', c.source, 'text', 'required')}${field('Width', 'width', c.width, 'number', 'min="160" max="1920" required')}${field('Height', 'height', c.height, 'number', 'min="120" max="1080" required')}${field('Capture FPS', 'capture_fps', c.capture_fps, 'number', 'min="1" max="30" required')}${field('Inference FPS', 'inference_fps', c.inference_fps, 'number', 'min="1" max="15" required')}${field('Priority (1–5)', 'priority', c.priority, 'number', 'min="1" max="5" required')}${field('Reconnect delay (s)', 'reconnect_timeout', c.reconnect_timeout, 'number', 'min="1" max="60" required')}</div>${select('Access point', 'access_point_id', '<option value="">Unassigned</option>' + options(state.points, 'name', c.access_point_id))}<label class="check"><input name="enabled" type="checkbox" ${c.enabled ? 'checked' : ''}> Enable camera</label><p class="muted">Network sources stay local. Saved source addresses are hidden; keep [configured] to retain the current value.</p>${submit(id ? 'Save camera' : 'Add camera')}`,
    async (data) => {
      const body = Object.fromEntries(data);
      for (const key of ['width', 'height', 'capture_fps', 'inference_fps', 'priority', 'reconnect_timeout'])
        body[key] = Number(body[key]);
      body.enabled = data.has('enabled');
      body.access_point_id = body.access_point_id || null;
      await api(id ? `/cameras/${id}` : '/cameras', id ? 'PUT' : 'POST', body);
      await reloadPage();
      modal.close();
      toast('Camera configuration saved');
    },
  );
}
function manageCameras() {
  dialog(
    'Camera sources',
    table(
      ['Camera', 'Status', 'Controls'],
      state.cameras.map(
        (c) =>
          `<tr><td>${e(c.name)}</td><td>${badge(c.status)}</td><td><div class="actions">${canOperate() ? `${btn(c.enabled ? 'Stop' : 'Start', c.enabled ? 'stop-camera' : 'start-camera', c.id)}${btn('Probe', 'probe-camera', c.id)}` : ''}${isAdmin() ? `${btn('Edit', 'edit-camera', c.id)}${btn('Delete', 'delete-camera', c.id, 'danger')}` : ''}${state.mode === 'demo' && canOperate() ? btn('Simulate disconnect', 'disconnect', c.id) : ''}</div></td></tr>`,
      ),
    ) +
      `<p class="muted">Probe reads current capture availability. Reconnect retries the configured source.</p><div class="actions"><button type="button" data-action="close">Done</button></div>`,
    async () => {},
  );
}
function userForm(id) {
  const u = state.users.find((u) => u.id === id) || {
    name: '',
    identifier: '',
    role_id: 'member',
    active: true,
  };
  dialog(
    id ? 'Edit user' : 'Create user',
    `${field('Full name', 'name', u.name, 'text', 'required maxlength="100"')}${field('Identifier / card reference', 'identifier', u.identifier, 'text', 'required maxlength="100"')}${select('Role', 'role_id', ['member', 'viewer', 'operator', 'admin'].map((r) => `<option ${u.role_id === r ? 'selected' : ''}>${r}</option>`).join(''))}${field('Console password (optional; at least 12 characters)', 'password', '', 'password', 'minlength="12" maxlength="128" autocomplete="new-password"')}${field('Alternative PIN (optional; 6–12 digits)', 'pin', '', 'password', 'pattern="[0-9]{6,12}" inputmode="numeric" autocomplete="new-password"')}<label class="check"><input name="active" type="checkbox" ${u.active ? 'checked' : ''}> Active profile</label>${submit(id ? 'Save profile' : 'Create profile')}`,
    async (data) => {
      const body = Object.fromEntries(data);
      body.active = data.has('active');
      for (const key of ['password', 'pin']) if (!body[key]) delete body[key];
      await api(id ? `/users/${id}` : '/users', id ? 'PUT' : 'POST', body);
      await reloadPage();
      modal.close();
      toast('Profile saved');
    },
  );
}
function enrollment(id) {
  const u = state.users.find((u) => u.id === id);
  if (!u) return;
  const steps = (step) =>
    `<div class="wizard-steps">${['Profile', 'Consent', 'Camera', 'Capture', 'Result'].map((s, i) => `<span class="${i === step ? 'current' : ''}">${i + 1}. ${s}</span>`).join('')}</div>`;
  dialog(
    'Voluntary enrollment',
    steps(0) +
      `<p>Enroll <strong>${e(u.name)}</strong> (${e(u.identifier)}).</p><p class="muted">You can revoke consent and delete this template from Users at any time. No raw images or video recordings are saved.</p>${submit('Continue')}`,
    async () => {
      dialog(
        'Biometric consent',
        steps(1) +
          `<p class="muted">Policy 1.0: local face verification for access to assigned entrances. Templates are encrypted. Participation is voluntary; PIN remains an alternative.</p><label class="check"><input type="checkbox" name="consent" required> I am this user or their authorized enrolling operator, and the user explicitly consents to local biometric enrollment.</label>${submit('Accept and select camera')}`,
        async () => {
          dialog(
            'Choose enrollment camera',
            steps(2) +
              select(
                'Online camera',
                'camera_id',
                options(state.cameras.filter((c) => c.status === 'ONLINE' && c.access_point_id)),
              ) +
              `<p class="muted">One face, even lighting, no strong blur. Three consistent samples are required. ${state.mode === 'demo' ? 'This demo uses fictional vectors instead of face images.' : ''}</p>${submit('Start capture')}`,
            async (data) => {
              const cameraId = data.get('camera_id');
              if (!cameraId) throw new Error('Choose an online camera assigned to an entrance');
              const session = await api('/enrollment', 'POST', {
                user_id: id,
                camera_id: cameraId,
                consent: true,
                policy_version: '1.0',
              });
              dialog(
                'Capture and quality check',
                steps(3) +
                  `<img class="preview" alt="Enrollment camera preview" src="/api/cameras/${encodeURIComponent(cameraId)}/stream"><p id="session-progress" data-session="${e(session.id)}" role="status">Waiting for samples…</p><p class="muted">Closing this window does not erase consent. Revoke it in Users if needed.</p>`,
                async () => {},
              );
              const result = await pollSession(session.id);
              if (!result) return;
              dialog(
                'Enrollment result',
                steps(4) +
                  `<p class="${result.state === 'STANDBY' ? 'green' : 'red'}">${e(result.reason)}</p><p class="muted">${state.mode === 'demo' ? 'SIMULATED template. No real biometric inference was performed.' : 'Temporary frames were not persisted.'}</p><div class="actions"><button type="button" data-action="close">Done</button></div>`,
                async () => {},
              );
              await load();
              renderPage();
            },
          );
        },
      );
    },
  );
}
function verificationForm() {
  dialog(
    'Start identity verification',
    `${select(
      'Claimed user identifier',
      'identifier',
      state.users
        .filter((u) => u.active && u.role_id === 'member')
        .map((u) => `<option value="${e(u.identifier)}">${e(u.name)} · ${e(u.identifier)}</option>`)
        .join(''),
    )}${select('Camera / access point', 'camera_id', options(state.cameras.filter((c) => c.access_point_id && c.status === 'ONLINE')))}${select('Authentication method', 'method', '<option value="face">Face · consent-based 1:1</option><option value="pin">Alternative PIN</option>')}${field('PIN (for PIN method only)', 'pin', '', 'password', 'inputmode="numeric" maxlength="12" autocomplete="off"')}${state.mode === 'demo' ? select('Simulated outcome (face only)', 'demo_result', '<option value="match">Matching identity</option><option value="mismatch">Mismatched identity</option><option value="spoof">Presentation attack</option><option value="uncertain">Uncertain liveness</option>') : ''}<p class="muted">Face verification requires prior enrollment. ${state.mode === 'demo' ? 'Demo Alex Morgan: PIN 123451.' : 'Keep looking at the camera: three consecutive LIVE matches and a valid access permission are required.'} The access policy is checked after identity verification.</p>${submit('Verify identity')}`,
    async (data) => {
      const body = Object.fromEntries(data);
      if (!body.pin) delete body.pin;
      const session = await api('/verification', 'POST', body);
      dialog(
        'Verification session',
        `<p id="session-progress" data-session="${e(session.id)}" role="status">${e(human(session.state))} · ${e(session.reason)}</p><div class="actions"><button type="button" data-action="close">Close</button></div>`,
        async () => {},
      );
      if (!terminal(session)) await pollSession(session.id);
      await load();
      updateLive();
    },
  );
}
function pointForm(id) {
  const p = state.points.find((p) => p.id === id) || { name: '', enabled: true, unlock_seconds: 3 };
  dialog(
    id ? 'Edit access point' : 'Add access point',
    `${field('Name', 'name', p.name, 'text', 'required maxlength="100"')}${field('Unlock duration (s)', 'unlock_seconds', p.unlock_seconds, 'number', 'min="1" max="10" required')}<label class="check"><input type="checkbox" name="enabled" ${p.enabled ? 'checked' : ''}> Access point enabled</label>${submit()}`,
    async (data) => {
      await api(id ? `/access-points/${id}` : '/access-points', id ? 'PUT' : 'POST', {
        name: data.get('name'),
        enabled: data.has('enabled'),
        unlock_seconds: Number(data.get('unlock_seconds')),
        zone_id: p.zone_id || null,
      });
      await reloadPage();
      modal.close();
    },
  );
}
async function permissionForm() {
  const schedules = await api('/schedules'),
    groups = await api('/groups');
  dialog(
    'Grant access',
    `${select('User (leave empty for group grant)', 'user_id', '<option value="">Select user…</option>' + options(state.users))}${select('Group (optional, instead of user)', 'group_id', '<option value="">No group</option>' + options(groups))}${select('Access point', 'access_point_id', options(state.points))}${select('Schedule (UTC)', 'schedule_id', '<option value="">Any time</option>' + options(schedules))}${field('Valid from (local time; optional)', 'valid_from', '', 'datetime-local')}${field('Expires (local time; optional)', 'expires_at', '', 'datetime-local')}<p class="muted">Choose exactly one user or group. Groups and UTC schedules can be created through the documented API.</p>${submit('Grant access')}`,
    async (data) => {
      const body = Object.fromEntries(data);
      for (const key of ['user_id', 'group_id', 'schedule_id']) body[key] = body[key] || null;
      for (const key of ['valid_from', 'expires_at'])
        body[key] = body[key] ? new Date(body[key]).toISOString() : null;
      await api('/permissions', 'POST', body);
      modal.close();
      renderPage();
    },
  );
}
async function confirmAction(title, explanation, action) {
  dialog(title, `<p>${e(explanation)}</p>${submit('Confirm')}`, async () => {
    await action();
    await reloadPage();
    modal.close();
  });
}
document.addEventListener('click', async (event) => {
  const button = event.target.closest('[data-action]');
  if (!button) return;
  const { action, id } = button.dataset;
  try {
    switch (action) {
      case 'navigate':
        state.page = id;
        renderPage();
        break;
      case 'close':
        modal.close();
        break;
      case 'theme':
        document.documentElement.dataset.theme =
          document.documentElement.dataset.theme === 'light' ? 'dark' : 'light';
        localStorage.setItem('theme', document.documentElement.dataset.theme);
        break;
      case 'logout':
        state.account = null;
        state.socket?.close();
        await api('/auth/logout', 'POST');
        await login();
        break;
      case 'grid':
        state.columns = Number(id);
        renderPage();
        break;
      case 'add-camera':
        cameraForm();
        break;
      case 'edit-camera':
        cameraForm(id);
        break;
      case 'manage-cameras':
        manageCameras();
        break;
      case 'add-user':
        userForm();
        break;
      case 'edit-user':
        userForm(id);
        break;
      case 'enroll':
        enrollment(id);
        break;
      case 'verify':
        verificationForm();
        break;
      case 'fullscreen': {
        const card = [...document.querySelectorAll('[data-camera]')].find((c) => c.dataset.camera === id);
        if (document.fullscreenElement) await document.exitFullscreen();
        else await card?.requestFullscreen();
        break;
      }
      case 'reconnect':
        await api(`/cameras/${id}/reconnect`, 'POST');
        await reloadPage();
        toast('Camera reconnect requested');
        break;
      case 'stop-camera':
      case 'start-camera':
        await api(`/cameras/${id}/${action === 'stop-camera' ? 'stop' : 'start'}`, 'POST');
        await reloadPage();
        manageCameras();
        break;
      case 'probe-camera': {
        const result = await api(`/cameras/${id}/probe`, 'POST');
        toast(
          `${human(result.status)} · ${f(result.capture_fps_actual)} FPS · ${result.error || 'No capture errors'}`,
        );
        break;
      }
      case 'disconnect':
        await api(`/demo/cameras/${id}/disconnect`, 'POST');
        toast('Simulated disconnect. Use Reconnect to restore the stream.');
        await reloadPage();
        modal.close();
        break;
      case 'delete-camera':
        await confirmAction(
          'Delete camera?',
          'The source configuration will be removed. Existing access events retain their access point.',
          () => api(`/cameras/${id}`, 'DELETE'),
        );
        break;
      case 'delete-user':
        await confirmAction(
          'Delete personal data?',
          'Delete this profile, template, consent, permissions and attributable historical events?',
          () => api(`/users/${id}`, 'DELETE'),
        );
        break;
      case 'revoke':
        await confirmAction(
          'Revoke biometric consent?',
          'The encrypted template will be deleted and active biometric sessions will fail closed. PIN permissions remain unchanged.',
          () => api(`/enrollment/${id}`, 'DELETE'),
        );
        break;
      case 'add-point':
        pointForm();
        break;
      case 'edit-point':
        pointForm(id);
        break;
      case 'unlock':
        await api(`/access-points/${id}/unlock`, 'POST');
        await load();
        updateLive();
        toast('Virtual door unlocked; auto-lock timer started');
        break;
      case 'add-permission':
        await permissionForm();
        break;
      case 'delete-permission':
        await confirmAction(
          'Revoke permission?',
          'This subject will no longer receive access through this grant.',
          () => api(`/permissions/${id}`, 'DELETE'),
        );
        break;
      case 'previous':
        state.eventPage = Math.max(1, state.eventPage - 1);
        await renderEvents();
        break;
      case 'next':
        state.eventPage++;
        await renderEvents();
        break;
    }
  } catch (err) {
    error(err.message);
  }
});
window.addEventListener('pagehide', () => {
  disposed = true;
  clearInterval(refreshTimer);
  clearTimeout(socketTimer);
  state.socket?.close();
});
try {
  state.account = await api('/auth/me');
  await boot();
} catch {
  await login();
}
