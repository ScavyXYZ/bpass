import { useEffect, useRef, useState } from 'react';
import type { FormEvent, ReactNode } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Activity,
  Camera as CameraIcon,
  ChartColumn,
  ChevronRight,
  Cpu,
  DoorOpen,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Plus,
  ScanFace,
  Settings,
  ShieldCheck,
  Sun,
  Users,
} from 'lucide-react';
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import type {
  Account,
  Camera,
  EventPage,
  Permission,
  Point,
  Session,
  Statistics,
  System,
  User,
} from '../types';
import { ApiError, human, number as n, request } from '../services/api';
import { useGateway } from '../hooks/useGateway';
import { Badge, Headline, Meter, Table } from '../components/ui';
import { ActionDialog, Input } from '../components/ActionDialog';
import { CameraCard } from '../components/CameraCard';
import { EnrollmentWizard, waitForSession } from '../features/EnrollmentWizard';

const navigation = [
  ['Overview', LayoutDashboard],
  ['Live Cameras', CameraIcon],
  ['Access Points', DoorOpen],
  ['Users', Users],
  ['Enrollment', ScanFace],
  ['Permissions', ShieldCheck],
  ['Events', ListChecks],
  ['Analytics', ChartColumn],
  ['Hardware', Cpu],
  ['System Monitor', Activity],
  ['Settings', Settings],
] as const;
type Page = (typeof navigation)[number][0];
type DialogState = {
  kind: 'camera' | 'user' | 'point' | 'permission' | 'verify' | 'confirm';
  id?: string;
  message?: string;
  action?: () => Promise<unknown>;
};

export function App() {
  const client = useQueryClient();
  const account = useQuery({
    queryKey: ['account'],
    queryFn: () => request<Account>('/auth/me'),
    retry: false,
    refetchInterval: 30_000,
  });
  const enabled = !!account.data;
  const cameras = useQuery({ queryKey: ['cameras'], queryFn: () => request<Camera[]>('/cameras'), enabled });
  const users = useQuery({ queryKey: ['users'], queryFn: () => request<User[]>('/users'), enabled });
  const points = useQuery({
    queryKey: ['points'],
    queryFn: () => request<Point[]>('/access-points'),
    enabled,
  });
  const system = useQuery({ queryKey: ['system'], queryFn: () => request<System>('/system'), enabled });
  const statistics = useQuery({
    queryKey: ['statistics'],
    queryFn: () => request<Statistics>('/statistics'),
    enabled,
  });
  const permissions = useQuery({
    queryKey: ['permissions'],
    queryFn: () => request<Permission[]>('/permissions'),
    enabled,
  });
  const [page, setPage] = useState<Page>('Live Cameras'),
    [columns, setColumns] = useState(2),
    [search, setSearch] = useState(''),
    [status, setStatus] = useState(''),
    [role, setRole] = useState('');
  const [eventPage, setEventPage] = useState(1),
    [eventFilters, setEventFilters] = useState('');
  const events = useQuery({
    queryKey: ['events', eventPage, eventFilters],
    queryFn: () => request<EventPage>(`/events?page=${eventPage}&limit=25&${eventFilters}`),
    enabled,
  });
  const [dialog, setDialog] = useState<DialogState | null>(null),
    [enrolling, setEnrolling] = useState<User | null>(null),
    [message, setMessage] = useState(''),
    [sessionResult, setSessionResult] = useState('');
  const [order, setOrder] = useState<string[]>(
    () => JSON.parse(localStorage.getItem('camera-order') || '[]') as string[],
  );
  const drag = useRef<string>('');
  const admin = account.data?.role_id === 'admin',
    operate = admin || account.data?.role_id === 'operator',
    demo = system.data?.mode === 'demo';
  useGateway(enabled);
  const cameraRows = cameras.data || [],
    userRows = users.data || [],
    pointRows = points.data || [];
  const refresh = async () => {
    await client.invalidateQueries({ predicate: (q) => q.queryKey[0] !== 'account' });
  };
  async function act(action: () => Promise<unknown>, notice = 'Changes saved') {
    try {
      await action();
      setMessage(notice);
      await refresh();
    } catch (err) {
      setMessage(err instanceof Error ? err.message : String(err));
    }
  }
  useEffect(() => {
    if (!message) return;
    const timer = setTimeout(() => setMessage(''), 6000);
    return () => clearTimeout(timer);
  }, [message]);
  useEffect(() => {
    document.documentElement.dataset.theme = localStorage.getItem('theme') || 'dark';
  }, []);
  const close = () => {
    setDialog(null);
    setSessionResult('');
  };
  function confirm(message: string, action: () => Promise<unknown>) {
    setDialog({ kind: 'confirm', message, action });
  }
  function reorder(source: string, target: string) {
    const ids = [...cameraRows]
      .sort(
        (a, b) =>
          (order.indexOf(a.id) < 0 ? 999 : order.indexOf(a.id)) -
          (order.indexOf(b.id) < 0 ? 999 : order.indexOf(b.id)),
      )
      .map((c) => c.id);
    const a = ids.indexOf(source),
      b = ids.indexOf(target);
    if (a < 0 || b < 0) return;
    [ids[a], ids[b]] = [ids[b], ids[a]];
    setOrder(ids);
    localStorage.setItem('camera-order', JSON.stringify(ids));
  }
  if (account.isPending)
    return (
      <div className="login">
        <p role="status">Connecting to local workspace…</p>
      </div>
    );
  if (!account.data) return <Login onSuccess={() => void client.invalidateQueries()} />;
  const recent = events.data?.items.slice(0, 5) || [];
  function statCards() {
    const online = cameraRows.filter((c) => c.status === 'ONLINE').length;
    return (
      <div className="stats">
        {[
          [
            'ONLINE CAMERAS',
            `${online} / ${cameraRows.length}`,
            `${cameraRows.length - online} offline or disabled`,
          ],
          ['ACCESS POINTS', statistics.data?.active_points || 0, 'Independent access policies'],
          [
            'REGISTERED USERS',
            statistics.data?.users || 0,
            `${userRows.filter((u) => u.enrolled).length} enrolled with consent`,
          ],
          [
            'ACCESS EVENTS',
            statistics.data?.events.total || 0,
            `${statistics.data?.events.granted || 0} granted · retained history`,
          ],
        ].map(([label, value, foot]) => (
          <div className="stat" key={label}>
            <div className="stat-label">{label}</div>
            <div className="stat-value">{value}</div>
            <div className="stat-foot">{foot}</div>
          </div>
        ))}
      </div>
    );
  }
  function resources() {
    const s = system.data;
    return (
      <>
        <Meter label="CPU utilization" value={s?.cpu_percent ?? null} />
        <Meter label="System memory" value={s?.ram_percent ?? null} />
        <Meter label="GPU utilization" value={s?.gpu.utilization ?? null} />
        <Meter
          label="VRAM"
          value={s?.gpu.vram_total_mb ? ((s.gpu.vram_used_mb || 0) / s.gpu.vram_total_mb) * 100 : null}
        />
        <div className="status-row">
          <span>Active sessions</span>
          <span>{s?.active_sessions || 0}</span>
        </div>
        <small>
          {s?.gpu.name || 'GPU metrics unavailable'} · {n(s?.process_ram_mb)} MB process RSS
        </small>
      </>
    );
  }
  function historyChart() {
    return (
      <div style={{ height: 200, padding: 16 }}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={system.data?.history || []}>
            <CartesianGrid stroke="var(--border)" vertical={false} />
            <XAxis dataKey="time" hide />
            <YAxis domain={[0, 100]} width={30} stroke="var(--muted)" fontSize={10} />
            <Tooltip
              contentStyle={{ background: 'var(--surface)', borderColor: 'var(--border)' }}
              labelFormatter={(label) => new Date(Number(label) * 1000).toLocaleTimeString()}
            />
            <Line
              name="CPU %"
              type="monotone"
              dataKey="cpu"
              stroke="var(--accent)"
              dot={false}
              isAnimationActive={false}
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
    );
  }
  function activity() {
    return recent.length ? (
      recent.map((event) => (
        <div className="event-item" key={event.id}>
          <div className="event-time">
            <span>{event.point_name}</span>
            <time>{new Date(event.created_at).toLocaleTimeString()}</time>
          </div>
          <strong>{event.user_name || 'Deleted profile'}</strong>
          <span className={`result ${event.result === 'ACCESS_GRANTED' ? 'green' : 'red'}`}>
            {human(event.result)}
          </span>
          <span className="muted">
            {' '}
            · {event.method}
            {event.simulated ? ' · simulated' : ''}
          </span>
        </div>
      ))
    ) : (
      <div className="empty">
        No access events yet.
        <br />
        Start a verification or unlock a virtual door.
      </div>
    );
  }
  function cameraTable() {
    return (
      <Table headers={['Camera', 'Status', 'Capture / ML FPS', 'Controls']}>
        {cameraRows.map((c) => (
          <tr key={c.id}>
            <td>{c.name}</td>
            <td>
              <Badge value={c.status} />
            </td>
            <td>
              {n(c.capture_fps_actual)} / {n(c.inference_fps_actual)}
            </td>
            <td>
              <div className="actions">
                {operate && (
                  <>
                    <button
                      onClick={() =>
                        void act(() => request(`/cameras/${c.id}/${c.enabled ? 'stop' : 'start'}`, 'POST'))
                      }
                    >
                      {c.enabled ? 'Stop' : 'Start'}
                    </button>
                    <button onClick={() => void act(() => request(`/cameras/${c.id}/reconnect`, 'POST'))}>
                      Reconnect
                    </button>
                  </>
                )}
                {admin && (
                  <>
                    <button onClick={() => setDialog({ kind: 'camera', id: c.id })}>Edit</button>
                    <button
                      className="danger"
                      onClick={() =>
                        confirm('Delete this camera configuration?', () =>
                          request(`/cameras/${c.id}`, 'DELETE'),
                        )
                      }
                    >
                      Delete
                    </button>
                  </>
                )}
                {demo && operate && (
                  <button
                    onClick={() =>
                      void act(
                        () => request(`/demo/cameras/${c.id}/disconnect`, 'POST'),
                        'Simulated disconnect; reconnect to restore',
                      )
                    }
                  >
                    Disconnect demo
                  </button>
                )}
              </div>
            </td>
          </tr>
        ))}
      </Table>
    );
  }
  let content: ReactNode;
  switch (page) {
    case 'Live Cameras': {
      const visible = [...cameraRows]
        .filter(
          (c) => c.name.toLowerCase().includes(search.toLowerCase()) && (!status || c.status === status),
        )
        .sort(
          (a, b) =>
            (order.indexOf(a.id) < 0 ? 999 : order.indexOf(a.id)) -
            (order.indexOf(b.id) < 0 ? 999 : order.indexOf(b.id)),
        )
        .slice(0, columns ** 2);
      content = (
        <>
          <Headline
            title="Live cameras"
            description="A real-time view of your entrances. Inference runs only during initiated sessions."
          >
            {operate && (
              <button onClick={() => setDialog({ kind: 'verify' })}>
                <ScanFace size={16} />
                Start verification
              </button>
            )}
            {admin && (
              <button className="primary" onClick={() => setDialog({ kind: 'camera' })}>
                <Plus size={16} />
                Add camera
              </button>
            )}
          </Headline>
          {statCards()}
          <div className="toolbar">
            <div className="toolbar-left">
              <input
                className="search"
                aria-label="Search cameras"
                placeholder="Search cameras…"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
              <select
                aria-label="Filter camera status"
                value={status}
                onChange={(e) => setStatus(e.target.value)}
              >
                <option value="">All statuses</option>
                {['ONLINE', 'OFFLINE', 'CONNECTING', 'RECONNECTING', 'ERROR', 'DISABLED'].map((s) => (
                  <option key={s}>{s}</option>
                ))}
              </select>
              <details>
                <summary>Manage camera sources</summary>
                {cameraTable()}
              </details>
            </div>
            <div className="segmented">
              {[1, 2, 3, 4].map((n) => (
                <button key={n} className={columns === n ? 'active' : ''} onClick={() => setColumns(n)}>
                  {n} × {n}
                </button>
              ))}
            </div>
          </div>
          <div className="workspace">
            <div className="camera-grid" style={{ gridTemplateColumns: `repeat(${columns},minmax(0,1fr))` }}>
              {visible.map((c, i) => (
                <CameraCard
                  key={c.id}
                  camera={c}
                  point={pointRows.find((p) => p.id === c.access_point_id)}
                  demo={demo}
                  operate={operate}
                  admin={admin}
                  onReconnect={() => void act(() => request(`/cameras/${c.id}/reconnect`, 'POST'))}
                  onEdit={() => setDialog({ kind: 'camera', id: c.id })}
                  onDrag={() => {
                    drag.current = c.id;
                  }}
                  onDrop={() => reorder(drag.current, c.id)}
                  onMove={(direction) => {
                    const target = visible[i + direction];
                    if (target) reorder(c.id, target.id);
                  }}
                />
              ))}
            </div>
            <aside className="rail">
              <section className="panel">
                <div className="panel-title">
                  Recent activity <span className="green">LIVE</span>
                </div>
                {activity()}
                <div className="panel-body">
                  <button onClick={() => setPage('Events')}>View all events</button>
                </div>
              </section>
              <section className="panel">
                <div className="panel-title">System performance</div>
                <div className="panel-body">{resources()}</div>
              </section>
            </aside>
          </div>
          <div className="footer-line">
            <span>
              Local processing · No cloud biometrics ·{' '}
              {demo ? 'All identities and results simulated' : 'Voluntary 1:1 verification'}
            </span>
            <span>Drag cameras to reorder, or use arrow controls</span>
          </div>
        </>
      );
      break;
    }
    case 'Overview':
    case 'Analytics':
      content = (
        <>
          <Headline
            title={page}
            description="Measured backend telemetry and retained access event aggregates."
          />
          {statCards()}
          <div className="two-columns">
            <section className="panel">
              <div className="panel-title">CPU utilization · measured</div>
              {historyChart()}
            </section>
            <section className="panel">
              <div className="panel-title">System health</div>
              <div className="panel-body">{resources()}</div>
            </section>
            <section className="panel">
              <div className="panel-title">Recent events</div>
              {activity()}
            </section>
            <section className="panel">
              <div className="panel-title">Hourly decisions (UTC)</div>
              <Table headers={['Hour', 'Total', 'Granted']}>
                {statistics.data?.hourly.map((h) => (
                  <tr key={h.hour}>
                    <td>{h.hour}:00</td>
                    <td>{h.count}</td>
                    <td>{h.granted}</td>
                  </tr>
                ))}
              </Table>
            </section>
          </div>
        </>
      );
      break;
    case 'Users':
    case 'Enrollment':
      content = (
        <>
          <Headline
            title={page}
            description="Manage profiles and voluntary consent. Raw face images are never saved by default."
          >
            {admin && (
              <button className="primary" onClick={() => setDialog({ kind: 'user' })}>
                <Plus size={16} />
                Add user
              </button>
            )}
          </Headline>
          {page === 'Enrollment' && (
            <div className="notice">
              Enrollment requires explicit consent and three consistent samples.{' '}
              {demo
                ? 'Demo uses deterministic fictional templates.'
                : 'Production models must be installed. Unknown liveness cannot open a door.'}
            </div>
          )}
          <div className="toolbar">
            <input
              className="search"
              aria-label="Search users"
              placeholder="Search users…"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <select aria-label="Filter role" value={role} onChange={(e) => setRole(e.target.value)}>
              <option value="">All roles</option>
              {['admin', 'operator', 'viewer', 'member'].map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          </div>
          <Table headers={['User / identifier', 'Role', 'Biometrics', 'Consent', 'Actions']}>
            {userRows
              .filter(
                (u) =>
                  (u.name + ' ' + u.identifier).toLowerCase().includes(search.toLowerCase()) &&
                  (!role || u.role_id === role),
              )
              .map((u) => (
                <tr key={u.id}>
                  <td>
                    {u.name}
                    <br />
                    <small>{u.identifier}</small>
                  </td>
                  <td>{u.role_id}</td>
                  <td>{u.enrolled ? 'Enrolled' : 'Not enrolled'}</td>
                  <td>{u.consent ? 'Granted' : 'Not granted'}</td>
                  <td>
                    <div className="actions">
                      {admin && <button onClick={() => setDialog({ kind: 'user', id: u.id })}>Edit</button>}
                      {operate && <button onClick={() => setEnrolling(u)}>Enroll</button>}
                      {operate && u.consent && (
                        <button
                          onClick={() =>
                            confirm('Revoke consent and delete this encrypted template?', () =>
                              request(`/enrollment/${u.id}`, 'DELETE'),
                            )
                          }
                        >
                          Revoke consent
                        </button>
                      )}
                      {admin && u.id !== account.data.id && (
                        <button
                          className="danger"
                          onClick={() =>
                            confirm(
                              'Delete profile, template, consent, permissions and attributable historical events?',
                              () => request(`/users/${u.id}`, 'DELETE'),
                            )
                          }
                        >
                          Delete
                        </button>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
          </Table>
        </>
      );
      break;
    case 'Access Points':
    case 'Hardware':
      content = (
        <>
          <Headline
            title={page}
            description="Independent access points and virtual actuators. Mock controllers require no physical hardware."
          >
            {admin && (
              <button className="primary" onClick={() => setDialog({ kind: 'point' })}>
                <Plus size={16} />
                Add access point
              </button>
            )}
          </Headline>
          <div className="cards">
            {pointRows.map((p) => (
              <section key={p.id} className="panel door">
                <span className="badge">{p.kind.toUpperCase()} CONTROLLER</span>
                <h3 style={{ marginTop: 16 }}>{p.name}</h3>
                <div className="door-graphic">
                  <div className={`door-shape ${p.state}`} aria-label={`Virtual door ${p.state}`} />
                </div>
                <div className="status-row">
                  <span>Door state</span>
                  <strong className={p.state === 'UNLOCKED' ? 'green' : 'muted'}>{p.state}</strong>
                </div>
                <div className="status-row">
                  <span>Access point</span>
                  <span>{p.enabled ? 'Enabled' : 'Disabled'}</span>
                </div>
                <div className="status-row">
                  <span>Auto-lock</span>
                  <span>{n(p.remaining_seconds || p.unlock_seconds)} s</span>
                </div>
                {admin && (
                  <div className="actions" style={{ marginTop: 16 }}>
                    <button
                      className="primary"
                      disabled={!p.enabled}
                      onClick={() =>
                        void act(
                          () => request(`/access-points/${p.id}/unlock`, 'POST'),
                          'Virtual door unlocked',
                        )
                      }
                    >
                      Manual unlock
                    </button>
                    <button onClick={() => setDialog({ kind: 'point', id: p.id })}>Edit</button>
                  </div>
                )}
              </section>
            ))}
          </div>
        </>
      );
      break;
    case 'Permissions':
      content = (
        <>
          <Headline
            title="Access permissions"
            description="Identity verification and policy evaluation are separate processes."
          >
            {admin && (
              <button className="primary" onClick={() => setDialog({ kind: 'permission' })}>
                Grant access
              </button>
            )}
          </Headline>
          <Table
            headers={['Subject', 'Access point', 'Valid from (UTC)', 'Expires (UTC)', 'Schedule', 'Actions']}
          >
            {permissions.data?.map((p) => (
              <tr key={p.id}>
                <td>{p.user_name || p.group_id}</td>
                <td>{p.point_name}</td>
                <td>{p.valid_from || 'Immediately'}</td>
                <td>{p.expires_at || 'No expiration'}</td>
                <td>{p.schedule_id || 'Any time'}</td>
                <td>
                  {admin && (
                    <button
                      className="danger"
                      onClick={() =>
                        confirm('Revoke this access grant?', () => request(`/permissions/${p.id}`, 'DELETE'))
                      }
                    >
                      Revoke
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </Table>
          <p className="role-note">
            Group grants and UTC schedules are also available through the documented API.
          </p>
        </>
      );
      break;
    case 'Events':
      content = (
        <>
          <Headline
            title="Access events"
            description="Filter retained decisions and export non-biometric CSV records."
          >
            {operate && <a href={`/api/events/export?${eventFilters}`}>Export CSV</a>}
          </Headline>
          <form
            className="toolbar"
            onSubmit={(e) => {
              e.preventDefault();
              const data = Object.fromEntries(new FormData(e.currentTarget)) as Record<string, string>;
              for (const key of ['since', 'until'])
                if (data[key]) data[key] = new Date(data[key]).toISOString();
              setEventFilters(new URLSearchParams(data).toString());
              setEventPage(1);
            }}
          >
            <div className="toolbar-left">
              <label>
                Camera
                <select name="camera_id">
                  <option value="">All cameras</option>
                  {cameraRows.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Entrance
                <select name="access_point_id">
                  <option value="">All entrances</option>
                  {pointRows.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Result
                <select name="result">
                  <option value="">All results</option>
                  {['ACCESS_GRANTED', 'ACCESS_DENIED', 'LIVENESS_FAILED', 'VERIFICATION_FAILED', 'ERROR'].map(
                    (v) => (
                      <option key={v}>{v}</option>
                    ),
                  )}
                </select>
              </label>
              <Input label="Since" name="since" type="datetime-local" />
              <Input label="Until" name="until" type="datetime-local" />
              <button>Apply filters</button>
            </div>
          </form>
          <Table headers={['Time (local)', 'User', 'Access point', 'Camera', 'Result', 'Method']}>
            {events.data?.items.map((v) => (
              <tr key={v.id}>
                <td>{new Date(v.created_at).toLocaleString()}</td>
                <td>{v.user_name || 'Deleted profile'}</td>
                <td>{v.point_name}</td>
                <td>{v.camera_id || '—'}</td>
                <td>
                  <Badge value={v.result} />
                </td>
                <td>
                  {v.method}
                  {v.simulated ? ' · simulated' : ''}
                </td>
              </tr>
            ))}
          </Table>
          <div className="pagination">
            <small>
              Page {eventPage} · {events.data?.total || 0} events
            </small>
            <div className="actions">
              <button disabled={eventPage === 1} onClick={() => setEventPage(eventPage - 1)}>
                Previous
              </button>
              <button
                disabled={eventPage * 25 >= (events.data?.total || 0)}
                onClick={() => setEventPage(eventPage + 1)}
              >
                Next
              </button>
            </div>
          </div>
        </>
      );
      break;
    case 'System Monitor':
      content = (
        <>
          <Headline
            title="System monitor"
            description="Real resource measurements. Demo inference figures measure the simulator only."
          />
          <div className="two-columns">
            <section className="panel">
              <div className="panel-title">Resources</div>
              <div className="panel-body">{resources()}</div>
            </section>
            <section className="panel">
              <div className="panel-title">CPU utilization</div>
              {historyChart()}
            </section>
          </div>
          <div style={{ marginTop: 20 }}>
            <Table
              headers={[
                'Camera',
                'State',
                'Capture FPS',
                'Inference FPS',
                'Latency ms',
                'Buffer',
                'Skipped frames',
                'Errors',
              ]}
            >
              {cameraRows.map((c) => (
                <tr key={c.id}>
                  <td>{c.name}</td>
                  <td>
                    <Badge value={c.status} />
                  </td>
                  <td>{n(c.capture_fps_actual)}</td>
                  <td>{n(c.inference_fps_actual)}</td>
                  <td>{n(c.inference_latency_ms)}</td>
                  <td>{c.queue_size}/1</td>
                  <td>{c.dropped_frames}</td>
                  <td>{c.errors}</td>
                </tr>
              ))}
            </Table>
          </div>
          <p className="muted">
            Uptime {n(system.data?.uptime_seconds)} s · Last end-to-end verification{' '}
            {n(system.data?.end_to_end_latency_ms)} ms · Process RSS {n(system.data?.process_ram_mb)} MB
          </p>
        </>
      );
      break;
    case 'Settings':
      content = (
        <>
          <Headline
            title="Workspace settings"
            description="Local retention policy and deployment readiness."
          />
          <div className="notice">
            {demo ? 'DEMO' : 'PRODUCTION'} workspace. Mode changes require a restart and use separate
            database/key directories.
          </div>
          {admin && <SettingsForm onSave={(body) => act(() => request('/settings', 'PUT', body))} />}
          <div className="notice" style={{ marginTop: 20 }}>
            Models: {system.data?.vision_ready ? 'Loaded' : system.data?.vision_error}
            <br />
            Liveness:{' '}
            {system.data?.liveness?.available
              ? 'MiniFASNet ready · three LIVE matches required'
              : 'Unavailable · face unlock blocked'}
            <br />
            Hardware: mock controller
            <br />
            <a href="/docs" target="_blank" rel="noopener">
              OpenAPI documentation
            </a>{' '}
            · <a href="/console/">Dependency-free recovery console</a>
          </div>
        </>
      );
      break;
  }
  async function submit(data: FormData) {
    if (!dialog) return;
    const values = Object.fromEntries(data) as Record<string, string | number | boolean | null>;
    switch (dialog.kind) {
      case 'confirm':
        await dialog.action?.();
        break;
      case 'camera':
        for (const key of [
          'width',
          'height',
          'capture_fps',
          'inference_fps',
          'priority',
          'reconnect_timeout',
        ])
          values[key] = Number(values[key]);
        values.enabled = data.has('enabled');
        values.access_point_id = values.access_point_id || null;
        await request(dialog.id ? `/cameras/${dialog.id}` : '/cameras', dialog.id ? 'PUT' : 'POST', values);
        break;
      case 'user':
        values.active = data.has('active');
        for (const key of ['password', 'pin']) if (!values[key]) delete values[key];
        await request(dialog.id ? `/users/${dialog.id}` : '/users', dialog.id ? 'PUT' : 'POST', values);
        break;
      case 'point':
        values.enabled = data.has('enabled');
        values.unlock_seconds = Number(values.unlock_seconds);
        await request(
          dialog.id ? `/access-points/${dialog.id}` : '/access-points',
          dialog.id ? 'PUT' : 'POST',
          values,
        );
        break;
      case 'permission':
        for (const key of ['expires_at', 'valid_from'])
          values[key] = values[key] ? new Date(String(values[key])).toISOString() : null;
        await request('/permissions', 'POST', values);
        break;
      case 'verify': {
        if (!values.pin) delete values.pin;
        const session = await request<Session>('/verification', 'POST', values);
        if (session.finished_at) setSessionResult(`${human(session.state)} · ${session.reason}`);
        else
          await waitForSession(session.id, (row) => setSessionResult(`${human(row.state)} · ${row.reason}`));
        await refresh();
        return;
      }
    }
    close();
    await refresh();
  }
  const camera = dialog?.id ? cameraRows.find((c) => c.id === dialog.id) : undefined,
    user = dialog?.id ? userRows.find((u) => u.id === dialog.id) : undefined,
    point = dialog?.id ? pointRows.find((p) => p.id === dialog.id) : undefined;
  const body =
    dialog?.kind === 'camera' ? (
      <>
        <Input label="Name" name="name" value={camera?.name} required />
        <div className="form-grid">
          <label>
            Source type
            <select name="source_type" defaultValue={camera?.source_type || (demo ? 'synthetic' : 'usb')}>
              {['synthetic', 'usb', 'virtual', 'rtsp', 'http', 'file']
                .filter((v) => demo || v !== 'synthetic')
                .map((v) => (
                  <option key={v}>{v}</option>
                ))}
            </select>
          </label>
          <Input
            label="Source address / device index"
            name="source"
            value={camera?.source || (demo ? '5' : '0')}
            required
          />
          <Input
            label="Width"
            name="width"
            value={camera?.width || 1280}
            type="number"
            min={160}
            max={1920}
          />
          <Input
            label="Height"
            name="height"
            value={camera?.height || 720}
            type="number"
            min={120}
            max={1080}
          />
          <Input
            label="Capture FPS"
            name="capture_fps"
            value={camera?.capture_fps || 20}
            type="number"
            min={1}
            max={30}
          />
          <Input
            label="Inference FPS"
            name="inference_fps"
            value={camera?.inference_fps || 8}
            type="number"
            min={1}
            max={15}
          />
          <Input
            label="Priority"
            name="priority"
            value={camera?.priority || 1}
            type="number"
            min={1}
            max={5}
          />
          <Input
            label="Reconnect delay (s)"
            name="reconnect_timeout"
            value={camera?.reconnect_timeout || 3}
            type="number"
            min={1}
            max={60}
          />
        </div>
        <label>
          Access point
          <select name="access_point_id" defaultValue={camera?.access_point_id || ''}>
            <option value="">Unassigned</option>
            {pointRows.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
        <label className="check">
          <input name="enabled" type="checkbox" defaultChecked={camera ? !!camera.enabled : true} />
          Enable camera
        </label>
        <p className="muted">Keep [configured] to retain the current source address.</p>
      </>
    ) : dialog?.kind === 'user' ? (
      <>
        <Input label="Full name" name="name" value={user?.name} required />
        {user ? (
          <Input label="Identifier" name="identifier" value={user.identifier} required />
        ) : (
          <small>Identifier generated automatically on save</small>
        )}
        <label>
          Role
          <select name="role_id" defaultValue={user?.role_id || 'member'}>
            {['member', 'viewer', 'operator', 'admin'].map((r) => (
              <option key={r}>{r}</option>
            ))}
          </select>
        </label>
        <Input label="Optional console password (12+ characters)" name="password" type="password" />
        <Input label="Optional alternative PIN (6–12 digits)" name="pin" type="password" />
        <label className="check">
          <input type="checkbox" name="active" defaultChecked={user ? !!user.active : true} />
          Active profile
        </label>
      </>
    ) : dialog?.kind === 'point' ? (
      <>
        <Input label="Name" name="name" value={point?.name} required />
        <Input
          label="Unlock duration (s)"
          name="unlock_seconds"
          type="number"
          value={point?.unlock_seconds || 3}
          min={1}
          max={10}
        />
        <label className="check">
          <input type="checkbox" name="enabled" defaultChecked={point ? !!point.enabled : true} />
          Enabled
        </label>
      </>
    ) : dialog?.kind === 'permission' ? (
      <>
        <label>
          User
          <select name="user_id" required>
            {userRows.map((u) => (
              <option key={u.id} value={u.id}>
                {u.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Access point
          <select name="access_point_id" required>
            {pointRows.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
        <Input label="Valid from (local; optional)" name="valid_from" type="datetime-local" />
        <Input label="Expires (local; optional)" name="expires_at" type="datetime-local" />
      </>
    ) : dialog?.kind === 'verify' ? (
      <>
        <label>
          Claimed identity
          <select name="identifier">
            {userRows
              .filter((u) => u.active && u.role_id === 'member')
              .map((u) => (
                <option key={u.id} value={u.identifier}>
                  {u.name} · {u.identifier}
                </option>
              ))}
          </select>
        </label>
        <label>
          Camera
          <select name="camera_id">
            {cameraRows
              .filter((c) => c.status === 'ONLINE' && c.access_point_id)
              .map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
          </select>
        </label>
        <label>
          Method
          <select name="method">
            <option value="face">Face · 1:1 verification</option>
            <option value="pin">Alternative PIN</option>
          </select>
        </label>
        <Input label="PIN (PIN method only)" name="pin" type="password" />
        {demo && (
          <label>
            Simulated face outcome
            <select name="demo_result">
              <option value="match">Matching identity</option>
              <option value="mismatch">Mismatch</option>
              <option value="spoof">Presentation attack</option>
              <option value="uncertain">Uncertain liveness</option>
            </select>
          </label>
        )}
        <p className="muted">Enroll before face verification. Demo Alex Morgan: PIN 123451.</p>
        <p role="status">{sessionResult}</p>
      </>
    ) : (
      <p>{dialog?.message}</p>
    );
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="brand">
          <span className="mark">b</span>bpass<span className="badge">LOCAL</span>
        </div>
        <div className="eyebrow">Workspace</div>
        <nav className="nav" aria-label="Main navigation">
          {navigation.map(([label, Icon]) => (
            <button
              key={label}
              className={page === label ? 'active' : ''}
              onClick={() => {
                setSearch('');
                setPage(label);
              }}
            >
              <Icon size={17} />
              {label}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <p className="connection">
            <span className={`dot ${system.isError ? '' : 'online'}`} />
            {system.isError ? 'Backend unavailable' : 'Local system connected'}
          </p>
          <span className="muted">
            bpass Community · v0.1.0
            <br />
            On-device processing
          </span>
        </div>
      </aside>
      <main>
        <header className="topbar">
          <div className="breadcrumb">
            Innovation campus
            <ChevronRight size={12} />
            <strong>{page}</strong>
          </div>
          <div className="top-actions">
            <span className="mode">{demo ? 'DEMO · SIMULATED' : 'PRODUCTION'}</span>
            <button
              aria-label="Toggle theme"
              onClick={() => {
                const next = document.documentElement.dataset.theme === 'light' ? 'dark' : 'light';
                document.documentElement.dataset.theme = next;
                localStorage.setItem('theme', next);
              }}
            >
              <Sun size={16} />
            </button>
            <span className="avatar" title={account.data.name}>
              {account.data.name
                .split(' ')
                .map((v) => v[0])
                .slice(0, 2)
                .join('')}
            </span>
            <button
              aria-label="Sign out"
              onClick={() =>
                void act(async () => {
                  await request('/auth/logout', 'POST');
                  client.clear();
                  await client.invalidateQueries();
                }, 'Signed out')
              }
            >
              <LogOut size={16} />
            </button>
          </div>
        </header>
        <section className="content">
          {[cameras, users, points, system, events].some((q) => q.isError) && (
            <p className="notice" role="alert">
              Some data could not be loaded. Retrying local backend connection…
            </p>
          )}
          {content}
        </section>
      </main>
      {dialog && (
        <ActionDialog
          key={`${dialog.kind}-${dialog.id}`}
          title={
            dialog.kind === 'confirm'
              ? 'Confirm action'
              : `${dialog.id ? 'Edit' : 'Create'} ${dialog.kind === 'verify' ? 'verification session' : dialog.kind}`
          }
          onClose={close}
          onSubmit={submit}
          submitLabel={
            dialog.kind === 'verify'
              ? 'Verify identity'
              : dialog.kind === 'confirm'
                ? 'Confirm'
                : 'Save changes'
          }
        >
          {body}
        </ActionDialog>
      )}
      {enrolling && (
        <EnrollmentWizard
          user={enrolling}
          cameras={cameraRows}
          demo={demo}
          onClose={() => setEnrolling(null)}
          onDone={() => void refresh()}
        />
      )}
      {message && (
        <div id="toast" role="status" style={{ display: 'block' }}>
          {message}
        </div>
      )}
    </div>
  );
}

function Login({ onSuccess }: { onSuccess: () => void }) {
  const [mode, setMode] = useState('production'),
    [error, setError] = useState(''),
    [busy, setBusy] = useState(false);
  useEffect(() => {
    void fetch('/health')
      .then((r) => r.json())
      .then((v: { mode: string }) => setMode(v.mode))
      .catch(() => {});
  }, []);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    try {
      await request('/auth/login', 'POST', Object.fromEntries(new FormData(event.currentTarget)));
      onSuccess();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Cannot connect to local backend');
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="login">
      <section className="panel login-box">
        <div className="brand">
          <span className="mark">b</span>bpass
        </div>
        <h1>Operations console</h1>
        <p className="muted">Secure local access. One workspace for every entrance.</p>
        <span className="mode">{mode === 'demo' ? 'DEMO · SYNTHETIC DATA' : 'PRODUCTION'}</span>
        <form key={mode} onSubmit={submit}>
          <label>
            Identifier
            <input
              name="identifier"
              defaultValue={mode === 'demo' ? 'admin' : ''}
              autoComplete="username"
              required
            />
          </label>
          <label>
            Password
            <input
              name="password"
              type="password"
              defaultValue={mode === 'demo' ? 'FacePass-Demo-2026!' : ''}
              autoComplete="current-password"
              required
            />
          </label>
          <p className="error-text" role="alert">
            {error}
          </p>
          <button className="primary" disabled={busy}>
            {busy ? 'Signing in…' : 'Sign in to workspace'}
          </button>
        </form>
        <p className="muted">Local processing. No cloud biometrics.</p>
      </section>
    </div>
  );
}
function SettingsForm({ onSave }: { onSave: (body: { retention_days: number }) => Promise<void> }) {
  const settings = useQuery({
    queryKey: ['settings'],
    queryFn: () => request<{ retention_days: number }>('/settings'),
  });
  if (settings.isPending) return <p role="status">Loading retention settings…</p>;
  if (settings.isError) return <p role="alert">Could not load retention settings.</p>;
  return (
    <section className="panel">
      <div className="panel-title">Data retention</div>
      <form
        className="panel-body"
        onSubmit={(e) => {
          e.preventDefault();
          void onSave({ retention_days: Number(new FormData(e.currentTarget).get('retention_days')) });
        }}
      >
        <Input
          key={settings.data?.retention_days}
          label="Retain event history (days)"
          name="retention_days"
          value={settings.data?.retention_days || 30}
          type="number"
          required
          min={1}
          max={3650}
        />
        <button className="primary">Save policy</button>
      </form>
    </section>
  );
}
