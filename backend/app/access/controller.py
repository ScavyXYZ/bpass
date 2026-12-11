from datetime import datetime, timezone

from app.database.store import Store


class AccessController:
    def __init__(self, store: Store):
        self.store = store

    def decide(
        self, user_id: str, point_id: str, verified: bool, now: datetime | None = None
    ) -> tuple[bool, str]:
        if not verified:
            return False, "Identity not verified"
        user = self.store.one("SELECT active FROM users WHERE id=?", (user_id,))
        point = self.store.one("SELECT enabled FROM access_points WHERE id=?", (point_id,))
        if not user or not user["active"]:
            return False, "User disabled or deleted"
        if not point or not point["enabled"]:
            return False, "Access point disabled or missing"
        now = now or datetime.now(timezone.utc)
        grants = self.store.all(
            "SELECT * FROM permissions WHERE access_point_id=? AND (user_id=? OR group_id IN (SELECT group_id FROM user_group_members WHERE user_id=?))",
            (point_id, user_id, user_id),
        )
        for grant in grants:
            if grant["valid_from"] and now < datetime.fromisoformat(grant["valid_from"]):
                continue
            if grant["expires_at"] and now >= datetime.fromisoformat(grant["expires_at"]):
                continue
            if grant["schedule_id"]:
                schedule = self.store.one(
                    "SELECT * FROM access_schedules WHERE id=?", (grant["schedule_id"],)
                )
                if not schedule or str(now.weekday()) not in schedule["weekdays"].split(","):
                    continue
                if not schedule["start_minute"] <= now.hour * 60 + now.minute < schedule["end_minute"]:
                    continue
            return True, "Permission and schedule valid"
        return False, "No current permission for this access point"
