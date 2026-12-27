import pytest
from conftest import registered

from trustnet.identity import Identity
from trustnet.messages import create_message
from trustnet.rules import Forbidden, receive


def send(identity, store, type, body=None):
    return receive(create_message(identity, "network", type, body or {}), store)


def test_new_agent_has_no_permissions_and_is_not_trusted(store, guard):
    profile = store.agent(guard.agent_id)
    assert profile.permissions == frozenset()
    assert not profile.trusted
    for type in ("job_offer", "propose_action", "device_command"):
        with pytest.raises(Forbidden):
            send(guard, store, type)


def test_only_listed_permissions_work(store, guard):
    store.set_permissions(guard.agent_id, ["propose_action"])
    assert send(guard, store, "propose_action")
    with pytest.raises(Forbidden, match="control_devices"):
        send(guard, store, "device_command", {"door": "main", "locked": False})


def test_correctly_signed_device_command_is_still_blocked(store):
    """The attacker signs honestly under its own name: the signature is fine."""
    attacker = registered(store, "Honest Looking Security")
    store.set_permissions(attacker.agent_id, ["propose_action"])
    with pytest.raises(Forbidden) as caught:
        send(attacker, store, "device_command", {"door": "main", "locked": False})
    assert caught.value.sender == attacker.agent_id
    who, what, why = store.read_log()[-1]
    assert "Honest Looking Security" in who and what == "refused: device_command"


@pytest.mark.parametrize("type", ["set_permissions", "set_owner", "set_trusted"])
def test_an_agent_cannot_change_its_own_profile(store, guard, type):
    before = store.agent(guard.agent_id)
    body = {"permissions": ["control_devices"], "owner": "x", "trusted": True}
    with pytest.raises(Forbidden, match="unknown message type"):
        send(guard, store, type, body)
    assert store.agent(guard.agent_id) == before


def test_registering_again_cannot_overwrite_a_profile(store, guard):
    before = store.agent(guard.agent_id)
    with pytest.raises(ValueError):
        store.add_agent("Another Name", guard.public_key_hex, "Another Owner")
    assert store.agent(guard.agent_id) == before


def test_stopped_agent_is_refused(store, guard):
    store.set_permissions(guard.agent_id, ["propose_action"])
    store.set_stopped(guard.agent_id, True)
    with pytest.raises(Forbidden, match="stopped"):
        send(guard, store, "propose_action")


@pytest.mark.parametrize("copy", ["night guard", "NIGHT GUARD", "Night-Guard ", "N.i.g.h.t guard"])
def test_look_alike_names_are_rejected(store, guard, copy):
    with pytest.raises(ValueError, match="already registered"):
        store.add_agent(copy, Identity.new().public_key_hex)
    assert len(store.agents()) == 1


@pytest.mark.parametrize("name", ["", " ... ", "x" * 41, "two\nlines"])
def test_unusable_names_are_rejected(store, name):
    with pytest.raises(ValueError):
        store.add_agent(name, Identity.new().public_key_hex)


def test_agent_is_shown_with_name_owner_and_short_id(store):
    some_id = store.add_agent("BrightAir", Identity.new().public_key_hex, "BrightAir Services")
    assert store.agent(some_id).label() == f"BrightAir (BrightAir Services) #{some_id[:8]}"


@pytest.mark.parametrize("copy", ["SafeVVatch", "Safe Watch", "safewatch."])
def test_names_that_only_look_alike_are_rejected(store, copy):
    store.add_agent("SafeWatch", Identity.new().public_key_hex)
    with pytest.raises(ValueError, match="already registered"):
        store.add_agent(copy, Identity.new().public_key_hex)


def test_digit_and_letter_look_alikes_are_rejected(store):
    store.add_agent("Sentinel", Identity.new().public_key_hex)
    for copy in ("Sent1nel", "Sentine1"):
        with pytest.raises(ValueError, match="already registered"):
            store.add_agent(copy, Identity.new().public_key_hex)


def test_letters_from_other_alphabets_are_refused(store):
    with pytest.raises(ValueError, match="plain English"):
        store.add_agent("S\u0430feWatch", Identity.new().public_key_hex)  # Cyrillic a
