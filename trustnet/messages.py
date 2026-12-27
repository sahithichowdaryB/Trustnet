"""Signed messages. Agents talk only through these, sent as JSON text."""

import json
import secrets
import time

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from trustnet.identity import Identity, signature_is_valid
from trustnet.storage import Store

MAX_AGE_SECONDS = 60
MAX_CLOCK_AHEAD_SECONDS = 5
MAX_LENGTH = 10_000


class Message(BaseModel):
    """The strict shape of a message. Extra or wrongly typed fields are refused."""

    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)

    sender: str = Field(max_length=64)
    recipient: str = Field(max_length=64)
    type: str = Field(max_length=40)
    body: dict
    nonce: str = Field(min_length=16, max_length=64)
    timestamp: float
    signature: str = Field(max_length=128)


class Rejected(Exception):
    """A message was refused. The text of the exception says why.

    A refusal here never names anyone to punish: either the signature does not
    prove who sent it, or it is a genuine old message that anyone could resend.
    """


def signed_bytes(fields: dict) -> bytes:
    """The exact bytes that are signed: every field except the signature."""
    unsigned = {key: value for key, value in fields.items() if key != "signature"}
    return json.dumps(
        unsigned, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def create_message(identity: Identity, recipient: str, type: str, body: dict,
                   now: float | None = None) -> str:
    fields = {
        "sender": identity.agent_id,
        "recipient": recipient,
        "type": type,
        "body": body,
        "nonce": secrets.token_hex(16),
        "timestamp": float(time.time() if now is None else now),
    }
    fields["signature"] = identity.sign(signed_bytes(fields))
    return json.dumps(fields)


def open_message(raw: str, store: Store, now: float | None = None) -> Message:
    """Check a received message. Returns it, or raises Rejected."""
    now = time.time() if now is None else now

    if len(raw) > MAX_LENGTH:
        raise Rejected("message is too long")
    try:
        message = Message.model_validate_json(raw)
        data = signed_bytes(message.model_dump())
    except (ValidationError, ValueError):
        raise Rejected("message does not match the required format") from None

    public_key = store.public_key_of(message.sender)
    if public_key is None:
        raise Rejected("sender is not registered")
    if not signature_is_valid(public_key, message.signature, data):
        raise Rejected("bad signature: forged or changed message")
    if message.sender == message.recipient:
        raise Rejected("sender and recipient are the same")
    age = now - message.timestamp
    if age > MAX_AGE_SECONDS:
        raise Rejected("message is too old")
    if age < -MAX_CLOCK_AHEAD_SECONDS:
        raise Rejected("message is dated in the future")

    # Recorded last, so a forger cannot use up a real sender's nonces.
    if not store.use_nonce(message.sender, message.nonce):
        raise Rejected("replayed message: this nonce was already used")

    return message
