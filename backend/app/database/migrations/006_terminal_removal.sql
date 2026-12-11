ALTER TABLE access_points ADD COLUMN deleted_at TEXT;
CREATE TRIGGER reject_removed_camera_insert BEFORE INSERT ON cameras
WHEN EXISTS (SELECT 1 FROM access_points WHERE id=NEW.access_point_id AND deleted_at IS NOT NULL)
BEGIN SELECT RAISE(ABORT,'Removed terminal'); END;
CREATE TRIGGER reject_removed_camera_update BEFORE UPDATE OF access_point_id ON cameras
WHEN EXISTS (SELECT 1 FROM access_points WHERE id=NEW.access_point_id AND deleted_at IS NOT NULL)
BEGIN SELECT RAISE(ABORT,'Removed terminal'); END;
CREATE TRIGGER reject_removed_grant BEFORE INSERT ON permissions
WHEN EXISTS (SELECT 1 FROM access_points WHERE id=NEW.access_point_id AND deleted_at IS NOT NULL)
BEGIN SELECT RAISE(ABORT,'Removed terminal'); END;
