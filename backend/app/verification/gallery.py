"""One immutable, normalized SFace matrix shared by all lanes."""

import asyncio
import numpy as np


class Gallery:
    def __init__(self, manager):
        self.m = manager
        self.key = None
        self.lock = asyncio.Lock()
        self.matrix = None
        self.people = []

    def version(self):
        revision = self.m.store.one("SELECT revision FROM gallery_version")["revision"]
        return revision, self.m.engine.model_id, tuple(self.m.config.turnstile_users)

    def build(self, key):
        allowed = set(key[2])
        rows = self.m.store.all(
            """SELECT u.id,u.identifier,u.hands_free,b.encrypted,b.created_at
               FROM biometric_templates b JOIN users u ON u.id=b.user_id
               WHERE b.model=? AND u.active=1 AND EXISTS
               (SELECT 1 FROM consent_records c WHERE c.user_id=u.id AND c.revoked_at IS NULL)""",
            (key[1],),
        )
        people, vectors = [], []
        for row in rows:
            if row["identifier"] in allowed or (self.m.config.prototype and row["hands_free"]):
                vectors.append(np.frombuffer(self.m.vault.decrypt(row["encrypted"]), dtype=np.float32))
                people.append((row["id"], row["created_at"], key[0]))
        if not vectors:
            return [], None
        matrix = np.stack(vectors)
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        if matrix.shape[1] != 128 or not np.isfinite(norms).all() or (norms < 1e-8).any():
            raise ValueError("Invalid SFace gallery")
        matrix /= norms
        matrix.flags.writeable = False
        return people, matrix

    async def refresh(self):
        async with self.lock:
            key = self.version()
            if key != self.key:
                self.key, self.people, self.matrix = None, [], None
                people, matrix = await asyncio.to_thread(self.build, key)
                if key != self.version():
                    return False
                self.key, self.people, self.matrix = key, people, matrix
            return True

    def match(self, vector):
        if self.matrix is None or vector.shape != (128,):
            return None
        norm = np.linalg.norm(vector)
        if not np.isfinite(norm) or norm < 1e-8:
            return None
        scores = np.einsum("ij,j->i", self.matrix, vector / norm)
        best = int(scores.argmax())
        score = scores[best]
        cfg = self.m.config
        if score < max(cfg.turnstile_threshold, cfg.similarity_threshold):
            return None
        scores[best] = -np.inf
        if score - scores.max() < cfg.turnstile_margin:
            return None
        return self.people[best]
