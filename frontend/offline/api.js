export async function api(path, method = 'GET', body, signal) {
  const response = await fetch(`/api${path}`, {
    method,
    signal,
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', 'X-FacePass-Client': 'console' },
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
  if (!response.ok) {
    const value = await response.json().catch(() => ({}));
    const detail = Array.isArray(value.detail) ? value.detail.map((d) => d.msg).join('; ') : value.detail;
    const error = new Error(detail || `Request failed (${response.status})`);
    error.status = response.status;
    throw error;
  }
  return response.json();
}
export const escape = (value) =>
  String(value ?? '').replace(
    /[&<>"']/g,
    (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c],
  );
export const human = (value) =>
  String(value ?? '')
    .replaceAll('_', ' ')
    .toLowerCase()
    .replace(/^./, (c) => c.toUpperCase());
export const time = (value) =>
  value
    ? new Date(value).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' })
    : '—';
export const format = (value) =>
  value == null ? 'Unavailable' : Number(value).toLocaleString(undefined, { maximumFractionDigits: 1 });
export const badge = (value) => `<span class="badge ${escape(value)}">${escape(human(value))}</span>`;
export const options = (items, key = 'name', selected = '') =>
  items
    .map(
      (item) =>
        `<option value="${escape(item.id)}" ${item.id === selected ? 'selected' : ''}>${escape(item[key])}</option>`,
    )
    .join('');
export const terminal = (row) => Boolean(row.finished_at);

export function sessionSummary(row) {
  const evidence =
    row.similarity == null
      ? ''
      : ` · Face ${row.face_match ? 'match' : 'mismatch'} · Cosine ${Number(row.similarity).toFixed(3)} · Liveness ${row.liveness}`;
  const pad =
    row.liveness_score == null
      ? ''
      : ` · PAD score ${Number(row.liveness_score).toFixed(3)} · LIVE frames ${row.consecutive_live ?? 0}`;
  return `${human(row.state)} · ${row.reason}${evidence}${pad}`;
}
