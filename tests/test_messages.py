import json

import pytest

from trustnet.identity import Identity
from trustnet.messages import Rejected, create_message, open_message, signed_bytes

NOW = 1_000_000.0


def command(identity, recipient="network", **body):
    return create_message(identity, recipient, "device_command",
                          body or {"door": "main", "locked": True}, now=NOW)


def changed(raw, **fields):
    return json.dumps({**json.loads(raw), **fields})


def test_genuine_message_is_accepted(store, guard):
    message = open_message(command(guard), store, now=NOW)
    assert message.sender == guard.agent_id
    assert message.body == {"door": "main", "locked": True}


# Impersonation: the signature check alone must stop all of these.
# These call open_message only, so no permission or safety rule helps.

def test_attacker_claiming_to_be_the_guard_is_rejected(store, guard, attacker):
    fields = json.loads(command(attacker, door="main", locked=False))
    fields["sender"] = guard.agent_id
    fields["signature"] = attacker.sign(signed_bytes(fields))
    with pytest.raises(Rejected, match="bad signature"):
        open_message(json.dumps(fields), store, now=NOW)


def test_changed_content_is_rejected(store, guard):
    raw = changed(command(guard), body={"door": "main", "locked": False})
    with pytest.raises(Rejected, match="bad signature"):
        open_message(raw, store, now=NOW)


def test_changed_recipient_is_rejected(store, guard):
    raw = changed(command(guard), recipient="someone else")
    with pytest.raises(Rejected, match="bad signature"):
        open_message(raw, store, now=NOW)


def test_replayed_message_is_rejected(store, guard):
    raw = command(guard)
    open_message(raw, store, now=NOW)
    with pytest.raises(Rejected, match="replayed"):
        open_message(raw, store, now=NOW + 1)


def test_old_message_is_rejected(store, guard):
    with pytest.raises(Rejected, match="too old"):
        open_message(command(guard), store, now=NOW + 61)


def test_message_from_the_future_is_rejected(store, guard):
    with pytest.raises(Rejected, match="future"):
        open_message(command(guard), store, now=NOW - 6)


def test_unregistered_sender_is_rejected(store):
    with pytest.raises(Rejected, match="not registered"):
        open_message(command(Identity.new()), store, now=NOW)


def test_forgery_does_not_use_up_the_real_nonce(store, guard):
    raw = command(guard)
    with pytest.raises(Rejected):
        open_message(changed(raw, body={"door": "main", "locked": False}), store, now=NOW)
    assert open_message(raw, store, now=NOW)


def test_message_to_self_is_rejected(store, guard):
    raw = command(guard, recipient=guard.agent_id)
    with pytest.raises(Rejected, match="sender and recipient are the same"):
        open_message(raw, store, now=NOW)


@pytest.mark.parametrize("raw", [
    "not json",
    "[]",
    "{}",
    "x" * 20_000,
])
def test_junk_is_rejected(store, raw):
    with pytest.raises(Rejected):
        open_message(raw, store, now=NOW)


@pytest.mark.parametrize("fields", [
    {"extra": "field"},
    {"timestamp": "now"},
    {"timestamp": float("nan")},  # NaN would slip through the age check
    {"body": "not a dictionary"},
    {"body": {"level": float("inf")}},
    {"nonce": "short"},
])
def test_wrong_format_is_rejected(store, guard, fields):
    with pytest.raises(Rejected, match="format"):
        open_message(changed(command(guard), **fields), store, now=NOW)
