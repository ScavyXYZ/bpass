"""Synthetic gallery only. No camera, production database or unlock commands."""

import asyncio
import sys
import tempfile
from pathlib import Path
from time import perf_counter
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.core.config import Config
from app.core.security import Vault
from app.database.store import Store, utcnow
from app.verification.gallery import Gallery


async def measure(root):
    ids = [f"member-{i}" for i in range(5000)]
    path = root / "participants.txt"
    path.write_text("\n".join(ids), encoding="utf-8")
    cfg = Config(_env_file=None, turnstile_file=path)
    store = Store(root / "bench.db")
    vault = Vault(root)
    rng = np.random.default_rng(42)
    vectors = rng.standard_normal((5000, 128), dtype=np.float32)
    now = utcnow()
    with store.transaction() as db:
        db.execute("INSERT INTO roles VALUES ('member','Member')")
        db.executemany(
            "INSERT INTO users(id,name,identifier,role_id,created_at) VALUES (?,?,?,'member',?)",
            [(i, i, i, now) for i in ids],
        )
        db.executemany(
            "INSERT INTO consent_records(id,user_id,granted_at,policy_version) VALUES (?,?,?,'1')",
            [(i, i, now) for i in ids],
        )
        db.executemany(
            "INSERT INTO biometric_templates VALUES (?,?,'bench',?)",
            [(i, vault.encrypt(v.tobytes()), now) for i, v in zip(ids, vectors)],
        )
    gallery = Gallery(
        SimpleNamespace(config=cfg, store=store, vault=vault, engine=SimpleNamespace(model_id="bench"))
    )
    start = perf_counter()
    assert await gallery.refresh() and len(gallery.people) == 5000
    print("build_ms", round((perf_counter() - start) * 1000, 2), "matrix_bytes", gallery.matrix.nbytes)
    times = []
    for i in rng.integers(0, 5000, 500):
        start = perf_counter()
        assert await gallery.refresh()
        match = gallery.match(vectors[i])
        times.append((perf_counter() - start) * 1000)
        assert match[0] == ids[i]
    print("500 lookups incl. SQLite version check, p50/p95 ms", np.percentile(times, [50, 95]))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        asyncio.run(measure(Path(folder)))
