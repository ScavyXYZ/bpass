ALTER TABLE verification_sessions ADD COLUMN face_match INTEGER CHECK(face_match IN (0,1));
ALTER TABLE verification_sessions ADD COLUMN similarity REAL;
ALTER TABLE verification_sessions ADD COLUMN liveness TEXT NOT NULL DEFAULT 'UNKNOWN';
ALTER TABLE verification_sessions ADD COLUMN model_id TEXT;
ALTER TABLE verification_sessions ADD COLUMN quality REAL;
ALTER TABLE verification_sessions ADD COLUMN detection_confidence REAL;
