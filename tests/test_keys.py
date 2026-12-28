"""Short-lived keys, and replacing a long-term key."""

import json

import pytest

from trustnet.agents import create_cast, replace_keys
from trustnet.identity import CREDENTIAL_SECONDS, Identity, OwnerKey, RunningKey
from trustnet.messages import Rejected, create_message, open_message, signed_bytes
from trustnet.reputation import score

NOW = 1_000_000.0


@pytest.fixture
def safewatch(store):
    owners = {}
    running = create_cast(store, owners=owners)["SafeWatch"]
    return owners[running.agent_id], running


class Thief:
    """Holds a copy of a running agent's short-lived key. It cannot renew it."""

    def __init__(self, running, at):
        self.agent_id, self.stolen = running.agent_id, running.credential(at)
        self.key = running._key

    def credential(self, now):
        return self.stolen

    def sign(self, data):
        return self.key.sign(data)


def send(key, at):
    return create_message(key, "network", "report", {}, now=at)


def test_running_key_is_accepted_and_renews_itself(store, safewatch):
    _, running = safewatch
    for at in (NOW, NOW + CREDENTIAL_SECONDS * 3):
        assert open_message(send(running, at), store, now=at).sender == running.agent_id


def test_stolen_running_key_expires(store, safewatch):
    stolen = Thief(safewatch[1], NOW)
    assert open_message(send(stolen, NOW + 10), store, now=NOW + 10)
    later = NOW + CREDENTIAL_SECONDS + 1
    with pytest.raises(Rejected, match="expired"):
        open_message(send(stolen, later), store, now=later)


def test_replacing_keys_kills_stolen_ones_and_keeps_id_and_score(store, safewatch):
    owner, running = safewatch
    stolen, before = Thief(running, NOW), score(store, running.agent_id)
    replace_keys(store, owner, running)
    with pytest.raises(Rejected, match="current key"):
        open_message(send(stolen, NOW + 1), store, now=NOW + 1)
    assert open_message(send(running, NOW + 2), store, now=NOW + 2).sender == owner.agent_id
    assert score(store, owner.agent_id) == before


def test_long_term_key_cannot_sign_messages_itself(store):
    root = Identity.new()
    some_id = store.add_agent("Keeper", root.public_key_hex)
    store.require_credential(some_id)
    with pytest.raises(Rejected, match="long-term key"):
        open_message(send(root, NOW), store, now=NOW)


def test_a_thief_cannot_extend_or_borrow_a_credential(store, safewatch):
    _, running = safewatch
    fields = json.loads(send(Thief(running, NOW), NOW))
    fields["credential"]["expires"] += 3600
    with pytest.raises(Rejected, match="current key"):
        open_message(json.dumps(fields), store, now=NOW)

    # A credential signed by somebody else's long-term key.
    forger = RunningKey(OwnerKey(Identity.new()))
    fields = json.loads(send(forger, NOW))
    fields["sender"] = fields["credential"]["agent"] = running.agent_id
    fields["signature"] = forger.sign(signed_bytes(fields))
    with pytest.raises(Rejected, match="current key"):
        open_message(json.dumps(fields), store, now=NOW)
