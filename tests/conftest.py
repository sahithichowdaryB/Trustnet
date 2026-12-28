import pytest

from trustnet.identity import Identity
from trustnet.storage import Store


@pytest.fixture
def store():
    store = Store()
    yield store
    store.close()


def registered(store: Store, name: str) -> Identity:
    identity = Identity.new()
    store.add_agent(name, identity.public_key_hex)
    return identity


@pytest.fixture
def guard(store):
    return registered(store, "Night Guard")


@pytest.fixture
def attacker(store):
    return registered(store, "Attacker")


@pytest.fixture(autouse=True)
def no_real_ai(monkeypatch):
    """A key exported in the terminal must never make the tests spend money."""
    for name in ("ANTHROPIC_API_KEY", "OPENROUTER_API_KEY"):
        monkeypatch.delenv(name, raising=False)
