ALTER TABLE verification_sessions ADD COLUMN liveness_score REAL;
ALTER TABLE verification_sessions ADD COLUMN liveness_reason TEXT;
ALTER TABLE verification_sessions ADD COLUMN liveness_model TEXT;
ALTER TABLE verification_sessions ADD COLUMN consecutive_live INTEGER NOT NULL DEFAULT 0;
