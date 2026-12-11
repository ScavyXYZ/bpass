ALTER TABLE access_points ADD COLUMN direction TEXT NOT NULL DEFAULT 'in' CHECK(direction IN ('in','out'));
ALTER TABLE users ADD COLUMN hands_free INTEGER NOT NULL DEFAULT 0;
CREATE TABLE passages (
 event_id TEXT PRIMARY KEY REFERENCES access_events(id) ON DELETE CASCADE,
 direction TEXT NOT NULL, terminal TEXT NOT NULL, camera TEXT NOT NULL,
 photo BLOB NOT NULL
);
CREATE INDEX passage_time ON access_events(created_at DESC);
