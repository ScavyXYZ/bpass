"""Create a separate real-camera presentation layout without resetting existing records."""

import json
import sqlite3

from app.database.seed import seed
from app.database.store import Store


def prepare_showcase(config, usb_indices):
    if len(usb_indices) not in (3, 4) or len(set(usb_indices)) != len(usb_indices):
        raise ValueError("Choose 3 or 4 different USB indices; the last camera is the checkout.")
    if any(index < 0 or index > 999 for index in usb_indices):
        raise ValueError("USB indices must be between 0 and 999.")
    if config.mode != "production" or not config.prototype:
        raise ValueError("The real showcase needs production models and automatic prototype lanes.")
    path = config.directory / "facepass.sqlite3"
    layout = json.dumps(list(usb_indices))
    if path.exists():
        # Inspect first: an unrelated existing database must not even be migrated.
        with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
            try:
                row = db.execute("SELECT value FROM settings WHERE key='showcase_usb'").fetchone()
            except sqlite3.Error:
                row = None
        if not row or row[0] != layout:
            raise ValueError(
                "This workspace has other settings. Use a new --data-dir, or edit cameras in the console. "
                "Existing data was not changed."
            )
        return False
    store = Store(path)
    seed(store, config)
    with store.transaction() as db:
        for channel, index in enumerate(usb_indices, 1):
            checkout = channel == len(usb_indices)
            point = None if checkout else f"showcase-door-{channel}"
            name = "Буфет" if checkout else f"Пост {channel}"
            if not checkout:
                db.execute("INSERT INTO access_points(id,name) VALUES(?,?)", (point, name))
                db.execute(
                    "INSERT INTO hardware_devices(id,access_point_id,kind) VALUES(?,?,'mock')",
                    (f"showcase-mock-{channel}", point),
                )
            db.execute(
                """INSERT INTO cameras(id,name,source_type,source,width,height,capture_fps,
                inference_fps,access_point_id,checkout) VALUES(?,?,'usb',?,640,480,20,6,?,?)""",
                (f"showcase-cam-{channel}", name, str(index), point, int(checkout)),
            )
        db.execute("INSERT INTO settings(key,value) VALUES('showcase_usb',?)", (layout,))
    return True
