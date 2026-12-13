ALTER TABLE users ADD COLUMN face_pay INTEGER NOT NULL DEFAULT 0 CHECK(face_pay IN (0,1));
ALTER TABLE cameras ADD COLUMN checkout INTEGER NOT NULL DEFAULT 0 CHECK(checkout IN (0,1) AND (checkout=0 OR access_point_id IS NULL));
CREATE TABLE wallet_entries (
 seq INTEGER PRIMARY KEY,
 operation_id TEXT NOT NULL UNIQUE,
 user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
 actor_id TEXT REFERENCES users(id) ON DELETE SET NULL,
 camera_id TEXT,
 station TEXT,
 kind TEXT NOT NULL CHECK(kind IN ('credit','paid','insufficient')),
 amount INTEGER NOT NULL CHECK(amount>0 AND typeof(amount)='integer'),
 balance INTEGER NOT NULL CHECK(balance>=0 AND typeof(balance)='integer'),
 created_at TEXT NOT NULL
);
CREATE INDEX wallet_member ON wallet_entries(user_id,seq DESC);
