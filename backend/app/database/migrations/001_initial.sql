CREATE TABLE roles (id TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL);
CREATE TABLE user_groups (id TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL);
CREATE TABLE users (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, identifier TEXT UNIQUE NOT NULL,
 role_id TEXT NOT NULL REFERENCES roles(id), password_hash TEXT,
 pin_hash TEXT, active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)), created_at TEXT NOT NULL
);
CREATE TABLE user_group_members (user_id TEXT REFERENCES users(id) ON DELETE CASCADE, group_id TEXT REFERENCES user_groups(id) ON DELETE CASCADE, PRIMARY KEY(user_id,group_id));
CREATE TABLE access_zones (id TEXT PRIMARY KEY, name TEXT NOT NULL UNIQUE);
CREATE TABLE access_points (id TEXT PRIMARY KEY, name TEXT NOT NULL, zone_id TEXT REFERENCES access_zones(id), enabled INTEGER NOT NULL DEFAULT 1, unlock_seconds REAL NOT NULL DEFAULT 3 CHECK(unlock_seconds BETWEEN 1 AND 10));
CREATE TABLE cameras (
 id TEXT PRIMARY KEY, name TEXT NOT NULL, source_type TEXT NOT NULL, source TEXT NOT NULL,
 width INTEGER NOT NULL, height INTEGER NOT NULL, capture_fps REAL NOT NULL, inference_fps REAL NOT NULL,
 access_point_id TEXT REFERENCES access_points(id), enabled INTEGER NOT NULL DEFAULT 1,
 priority INTEGER NOT NULL DEFAULT 1, reconnect_timeout REAL NOT NULL DEFAULT 3
);
CREATE TABLE access_schedules (id TEXT PRIMARY KEY, name TEXT NOT NULL, weekdays TEXT NOT NULL DEFAULT '0,1,2,3,4,5,6', start_minute INTEGER NOT NULL DEFAULT 0 CHECK(start_minute BETWEEN 0 AND 1439), end_minute INTEGER NOT NULL DEFAULT 1440 CHECK(end_minute BETWEEN 1 AND 1440));
CREATE TABLE permissions (
 id TEXT PRIMARY KEY, user_id TEXT REFERENCES users(id) ON DELETE CASCADE,
 group_id TEXT REFERENCES user_groups(id) ON DELETE CASCADE,
 access_point_id TEXT NOT NULL REFERENCES access_points(id) ON DELETE CASCADE,
 schedule_id TEXT REFERENCES access_schedules(id), valid_from TEXT, expires_at TEXT,
 CHECK ((user_id IS NOT NULL) != (group_id IS NOT NULL))
);
CREATE INDEX permission_subject ON permissions(user_id,access_point_id);
CREATE TABLE consent_records (id TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, granted_at TEXT NOT NULL, revoked_at TEXT, policy_version TEXT NOT NULL);
CREATE TABLE biometric_templates (user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE, encrypted BLOB NOT NULL, model TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE verification_sessions (id TEXT PRIMARY KEY, user_id TEXT REFERENCES users(id) ON DELETE SET NULL, camera_id TEXT REFERENCES cameras(id) ON DELETE SET NULL, access_point_id TEXT REFERENCES access_points(id), state TEXT NOT NULL, reason TEXT, created_at TEXT NOT NULL, finished_at TEXT, latency_ms REAL, simulated INTEGER NOT NULL DEFAULT 0);
CREATE TABLE access_events (id TEXT PRIMARY KEY, user_id TEXT REFERENCES users(id) ON DELETE SET NULL, camera_id TEXT REFERENCES cameras(id) ON DELETE SET NULL, access_point_id TEXT REFERENCES access_points(id), session_id TEXT REFERENCES verification_sessions(id) ON DELETE SET NULL, result TEXT NOT NULL, reason TEXT NOT NULL, method TEXT NOT NULL, created_at TEXT NOT NULL, simulated INTEGER NOT NULL DEFAULT 0);
CREATE INDEX events_time ON access_events(created_at);
CREATE INDEX sessions_camera ON verification_sessions(camera_id,state);
CREATE TABLE system_events (id TEXT PRIMARY KEY, kind TEXT NOT NULL, actor_id TEXT REFERENCES users(id) ON DELETE SET NULL, message TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE hardware_devices (id TEXT PRIMARY KEY, access_point_id TEXT UNIQUE NOT NULL REFERENCES access_points(id), kind TEXT NOT NULL, configuration TEXT NOT NULL DEFAULT '{}');
CREATE TABLE auth_sessions (token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE, expires_at TEXT NOT NULL);
