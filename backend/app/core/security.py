"""Opaque revocable sessions, scrypt credentials, authenticated encryption."""

import base64
import hashlib
import hmac
import secrets
from pathlib import Path

from cryptography.fernet import Fernet


def password_hash(value: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(value.encode(), salt=salt, n=16384, r=8, p=1)
    return base64.b64encode(salt + digest).decode()


def password_matches(value: str, stored: str) -> bool:
    try:
        raw = base64.b64decode(stored)
        digest = hashlib.scrypt(value.encode(), salt=raw[:16], n=16384, r=8, p=1)
        return hmac.compare_digest(digest, raw[16:])
    except (ValueError, TypeError):
        return False


def token_digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


class Vault:
    def __init__(self, directory: Path):
        directory.mkdir(parents=True, exist_ok=True)
        key_file = directory / "template.key"
        try:
            with key_file.open("xb") as handle:
                handle.write(Fernet.generate_key())
            key_file.chmod(0o600)
        except FileExistsError:
            pass
        self.cipher = Fernet(key_file.read_bytes())

    def encrypt(self, value: bytes) -> bytes:
        return self.cipher.encrypt(value)

    def decrypt(self, value: bytes) -> bytes:
        return self.cipher.decrypt(value)
