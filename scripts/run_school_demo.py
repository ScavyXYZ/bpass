"""Local school presentation with fictional records, synthetic frames and no device commands."""

import os
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

import numpy as np
import uvicorn

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def school_app(directory):
    from app.api.payments import Operation, record
    from app.core.config import Config
    from app.core.security import Vault, password_hash
    from app.database.seed import seed
    from app.database.store import Store, utcnow
    from app.main import create_app
    from app.verification.manager import ActiveSession, VerificationManager

    config = Config(
        _env_file=None,
        mode="demo",
        data_dir=directory,
        led_port=None,
        detector=directory / "synthetic-only",
        turnstile_users=[],
        turnstile_file=None,
    )
    if config.directory.exists():
        raise ValueError("School demo needs a new empty workspace")
    store = Store(config.directory / "facepass.sqlite3")
    seed(store, config)
    vault = Vault(config.directory)
    with store.transaction() as db:
        for number, name in [
            (1, "Головний пост"),
            (2, "Бічний пост"),
            (3, "Службовий пост"),
        ]:
            db.execute("UPDATE access_points SET name=? WHERE id=?", (name, f"door-{number}"))
            db.execute("UPDATE cameras SET name=? WHERE id=?", ("Камера · " + name, f"cam-0{number}"))
        db.execute(
            "UPDATE cameras SET name='Шкільний буфет',access_point_id=NULL,checkout=1 WHERE id='cam-04'"
        )
        db.execute("DELETE FROM hardware_devices WHERE access_point_id='door-4'")
        db.execute("DELETE FROM access_points WHERE id='door-4'")
        for i in (1, 2, 3):
            db.execute(
                "UPDATE users SET name=?,identifier=?,face_pay=? WHERE id=?",
                (f"Учасник {i}", f"S-{i:03}", int(i != 3), f"demo-{i}"),
            )
            db.execute(
                "INSERT INTO permissions(id,user_id,access_point_id) VALUES(?,?,'door-2')",
                (str(uuid4()), f"demo-{i}"),
            )
        # S-001 is ready for the walkthrough. S-002 is for rehearsing enrollment.
        sample = VerificationManager.demo_observation(
            ActiveSession("", "demo-1", "cam-01", "door-1", "enroll")
        )
        encrypted = vault.encrypt(sample.embedding.astype(np.float32).tobytes())
        db.execute(
            "INSERT INTO biometric_templates VALUES('demo-1',?,'demo-synthetic-v1',?)", (encrypted, utcnow())
        )
        db.execute(
            "INSERT INTO consent_records(id,user_id,granted_at,policy_version) VALUES(?,'demo-1',?,'1.0')",
            (str(uuid4()), utcnow()),
        )
        db.execute(
            "INSERT INTO users(id,name,identifier,role_id,password_hash,created_at) VALUES('demo-guard','Охоронець','guard','operator',?,?)",
            (password_hash("FacePass-Demo-2026!"), utcnow()),
        )
    for member in ("demo-1", "demo-2"):
        record(store, Operation(operation_id=uuid4(), amount=10000), "admin", member)
    return create_app(config)


if __name__ == "__main__":
    os.chdir(ROOT)
    with TemporaryDirectory(prefix="bpass-school-") as tmp:
        app = school_app(Path(tmp))
        print("School demo: http://localhost:8010/console/?tab=points", flush=True)
        uvicorn.run(app, host="127.0.0.1", port=8010, log_level="warning")
