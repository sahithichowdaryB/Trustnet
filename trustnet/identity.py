"""Who an agent is: an Ed25519 key pair, and an id made from the public key."""

import hashlib
import os
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)


def agent_id(public_key_hex: str) -> str:
    """The id is the fingerprint of the public key, so nobody can pick it freely."""
    return hashlib.sha256(bytes.fromhex(public_key_hex)).hexdigest()[:32]


class Identity:
    """One agent's keys. The private key stays inside this object."""

    def __init__(self, private_key: Ed25519PrivateKey):
        self._private_key = private_key
        self.public_key_hex = private_key.public_key().public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        ).hex()
        self.agent_id = agent_id(self.public_key_hex)

    def sign(self, data: bytes) -> str:
        return self._private_key.sign(data).hex()

    def __repr__(self) -> str:
        # Safe to print or log: shows the id only.
        return f"Identity({self.agent_id})"

    @classmethod
    def new(cls) -> "Identity":
        """A fresh key that is only kept in memory."""
        return cls(Ed25519PrivateKey.generate())

    @classmethod
    def load_or_create(cls, name: str, keys_dir: Path) -> "Identity":
        """Read keys_dir/<name>.pem, or create it the first time."""
        keys_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = keys_dir / f"{name}.pem"
        if path.exists():
            key = serialization.load_pem_private_key(path.read_bytes(), password=None)
            return cls(key)

        key = Ed25519PrivateKey.generate()
        pem = key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        )
        # 0o600: only the current user can read the file.
        handle = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(handle, "wb") as file:
            file.write(pem)
        return cls(key)


def signature_is_valid(public_key_hex: str, signature_hex: str, data: bytes) -> bool:
    try:
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key_hex))
        key.verify(bytes.fromhex(signature_hex), data)
    except (InvalidSignature, ValueError):
        return False
    return True
