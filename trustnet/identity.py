"""Who an agent is: an Ed25519 key pair, and an id made from the public key.

An agent's long-term key stays with its owner (OwnerKey). The running agent only
gets a short-lived key with a credential the owner signed (RunningKey), so a
stolen running key stops working after a few minutes, and the owner can replace
the long-term key without the agent losing its id or reputation.
"""

import hashlib
import json
import os
import time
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

    def credential(self, now: float) -> None:
        """A plain key signs for itself and carries no credential."""
        return None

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


CREDENTIAL_SECONDS = 300
RENEW_BEFORE_SECONDS = 30


def credential_bytes(credential: dict) -> bytes:
    unsigned = {key: value for key, value in credential.items() if key != "signature"}
    return json.dumps(unsigned, sort_keys=True, separators=(",", ":")).encode()


class OwnerKey:
    """The long-term key, kept by the agent's owner and not by the running agent."""

    def __init__(self, root: Identity):
        self._root = root
        self.agent_id = root.agent_id  # stays the same when the key is replaced

    def issue(self, now: float) -> tuple[Identity, dict]:
        """A new short-lived key, and the owner's signed statement that it is good."""
        key = Identity.new()
        credential = {"agent": self.agent_id, "key": key.public_key_hex,
                      "issued": float(now), "expires": float(now + CREDENTIAL_SECONDS)}
        credential["signature"] = self._root.sign(credential_bytes(credential))
        return key, credential

    def replace(self) -> str:
        """Throw away the long-term key. Returns the new public key to register."""
        self._root = Identity.new()
        return self._root.public_key_hex


class RunningKey:
    """What a running agent holds: only the short-lived key."""

    def __init__(self, owner: OwnerKey):
        self.agent_id = owner.agent_id
        self._issue = owner.issue
        self._key = self._credential = None

    def credential(self, now: float) -> dict:
        """The current credential, renewed by the owner when it is nearly over."""
        if not (self._credential and self._credential["issued"] <= now
                < self._credential["expires"] - RENEW_BEFORE_SECONDS):
            self._key, self._credential = self._issue(now)
        return self._credential

    def sign(self, data: bytes) -> str:
        return self._key.sign(data)

    def forget(self) -> None:
        """Ask the owner again next time, for example after a key was replaced."""
        self._key = self._credential = None

    def copy(self, now: float) -> "StolenKey":
        """What a thief gets from the running agent."""
        return StolenKey(self.agent_id, self._key_for(now), self._credential)

    def _key_for(self, now: float) -> Identity:
        self.credential(now)
        return self._key

    def __repr__(self) -> str:
        return f"RunningKey({self.agent_id})"


class StolenKey:
    """A copied short-lived key. It cannot be renewed."""

    def __init__(self, agent_id: str, key: Identity, credential: dict):
        self.agent_id, self._key, self._stolen = agent_id, key, credential

    def credential(self, now: float) -> dict:
        return self._stolen

    def sign(self, data: bytes) -> str:
        return self._key.sign(data)


def signature_is_valid(public_key_hex: str, signature_hex: str, data: bytes) -> bool:
    try:
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(public_key_hex))
        key.verify(bytes.fromhex(signature_hex), data)
    except (InvalidSignature, ValueError):
        return False
    return True
