import pytest

from trustnet.agents import BUILDING_AGENT, Worker, create_cast
from trustnet.building import Building
from trustnet.identity import Identity
from trustnet.network import Network
from trustnet.reputation import score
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


class Setup:
    def __init__(self, store, approve=lambda agent, actions: True):
        self.store = store
        self.building = Building()
        self.cast = create_cast(store)
        self.workers = {i.agent_id: Worker(i, store) for i in self.cast.values()}
        self.asked = []

        def ask(agent, actions):
            self.asked.append(actions)
            return approve(agent, actions)

        self.network = Network(store, self.building, self.cast[BUILDING_AGENT],
                               self.workers, ask)

    def replace(self, name, worker_class):
        self.workers[self.cast[name].agent_id] = worker_class(self.cast[name], self.store)

    def score(self, name):
        return score(self.store, self.cast[name].agent_id)

    def room(self, name):
        return self.building.read_sensors()["rooms"][name]


@pytest.fixture
def setup(store):
    return Setup(store)
