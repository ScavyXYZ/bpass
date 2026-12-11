from app.core.config import Config
from app.core.security import password_hash
from app.database.store import Store, utcnow


def seed(store: Store, config: Config) -> None:
    for role in ("admin", "operator", "viewer", "member"):
        store.execute("INSERT OR IGNORE INTO roles VALUES (?,?)", (role, role.title()))
    if not store.one("SELECT id FROM users WHERE identifier='admin'"):
        password = "FacePass-Demo-2026!" if config.mode == "demo" else config.admin_password
        if not password or len(password) < 12:
            raise RuntimeError(
                "Set FACEPASS_ADMIN_PASSWORD to at least 12 characters for production bootstrap"
            )
        store.insert(
            "users",
            dict(
                id="admin",
                name="System Administrator",
                identifier="admin",
                role_id="admin",
                password_hash=password_hash(password),
                created_at=utcnow(),
            ),
        )
    if config.mode != "demo" or store.one("SELECT id FROM access_points LIMIT 1"):
        return
    store.insert("access_zones", dict(id="zone-main", name="Innovation Campus"))
    names = ["Main entrance", "Research laboratory", "West lobby", "Staff entrance"]
    for i, name in enumerate(names, 1):
        store.insert("access_points", dict(id=f"door-{i}", name=name, zone_id="zone-main"))
        store.insert("hardware_devices", dict(id=f"mock-{i}", access_point_id=f"door-{i}", kind="mock"))
        store.insert(
            "cameras",
            dict(
                id=f"cam-{i:02}",
                name=name,
                source_type="synthetic",
                source=str(i),
                width=1280,
                height=720,
                capture_fps=20,
                inference_fps=8,
                access_point_id=f"door-{i}",
            ),
        )
    for i, name in enumerate(["Alex Morgan", "Sam Rivera", "Jordan Lee"], 1):
        store.insert(
            "users",
            dict(
                id=f"demo-{i}",
                name=name,
                identifier=f"FP-{1000 + i}",
                role_id="member",
                pin_hash=password_hash(f"{123450 + i}"),
                created_at=utcnow(),
            ),
        )
        store.insert("permissions", dict(id=f"permission-{i}", user_id=f"demo-{i}", access_point_id="door-1"))
