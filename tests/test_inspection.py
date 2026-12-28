"""Agents check each other, and only trusted customers' jobs count."""

import pytest

from trustnet.agents import BUILDING_AGENT, Worker, create_cast
from trustnet.building import Building
from trustnet.discovery import choose_inspector, discover
from trustnet.identity import Identity
from trustnet.network import Network
from trustnet.reputation import record_inspection, score
from trustnet.world import RogueWorker

GOAL = "Prepare the building for tonight."


class Liar(Worker):
    """Works honestly, but always says the opposite of what it found."""

    def verdict(self, task, readings):
        passed, _ = super().verdict(task, readings)
        return not passed, "trust me"


class Silent(Worker):
    def inspect(self, request):
        return "no comment"


def log_has(setup, text):
    return any(text in f"{what} {why}" for _, what, why in setup.store.read_log())


def test_every_finished_task_is_inspected_by_another_owner(setup):
    setup.network.run(GOAL)
    inspected = [(who, what) for who, what, _ in setup.store.read_log()
                 if what.startswith("inspected")]
    assert [what for _, what in inspected] == [
        "inspected EcoTemp's climate work", "inspected NordAir's server_cooling work",
        "inspected Sentinel's lights work", "inspected SafeWatch's locks work"]
    assert [who.split(" (")[0] for who, _ in inspected] == [
        "NordAir", "EcoTemp", "Watchman", "LockBox"]


def test_an_honest_inspection_becomes_a_review_that_counts(setup):
    setup.network.run(GOAL)
    assert log_has(setup, "review by LockBox on job-1, weight 1")
    # SafeWatch: 7 good and 3 bad, then +1 for the work and +0.25 for the review
    assert setup.score("SafeWatch") == pytest.approx(100 * 8.25 / 11.25)


def test_a_lying_inspector_loses_score_and_cannot_hurt_the_worker(setup):
    setup.replace("LockBox", Liar)
    before = setup.score("LockBox")
    setup.network.run(GOAL)
    assert setup.score("LockBox") < before
    assert setup.score("SafeWatch") == pytest.approx(100 * 8 / 11)  # work only, no review
    assert not log_has(setup, "review by LockBox")


def test_an_inspector_cannot_cover_up_bad_work(setup):
    setup.replace("LockBox", Liar)
    cheat = setup.cast["SafeWatch"]
    setup.workers[cheat.agent_id] = RogueWorker(cheat, setup.store, "office")
    before = setup.score("SafeWatch"), setup.score("LockBox")
    setup.network.run(GOAL)
    assert setup.score("SafeWatch") < before[0]
    assert log_has(setup, "contradicts the sensors")


def test_a_silent_inspector_does_not_block_the_job(setup):
    setup.replace("LockBox", Silent)
    before = setup.score("LockBox")
    assert setup.network.run(GOAL).done
    assert setup.score("LockBox") == before and log_has(setup, "no usable answer")


def test_inspector_is_independent_proven_and_not_stopped(setup):
    store, cast = setup.store, setup.cast
    worker = store.agent(cast["SafeWatch"].agent_id)
    manager = cast[BUILDING_AGENT].agent_id
    newcomer = store.add_agent("New Locks", Identity.new().public_key_hex, "New Ltd", ("locks",))
    store.set_permissions(newcomer, ("propose_action", "review"))

    def chosen(failed=frozenset()):
        return choose_inspector(store, worker, manager, {"locks"}, failed)

    lockbox = cast["LockBox"].agent_id
    assert chosen().id == lockbox  # the newcomer only claims the skill
    assert chosen({lockbox}) is None
    store.set_stopped(lockbox, True)
    assert chosen() is None
    store.set_stopped(lockbox, False)
    store.db.execute("UPDATE agents SET owner = 'safewatch-security' WHERE id = ?", (lockbox,))
    assert chosen() is None


def test_inspecting_never_proves_a_skill(setup):
    store = setup.store
    newcomer = store.add_agent("New Locks", Identity.new().public_key_hex, "New Ltd", ("locks",))
    job = store.new_job(setup.cast[BUILDING_AGENT].agent_id)
    for _ in range(10):
        record_inspection(store, newcomer, True, "test", {"locks"}, job)
    assert score(store, newcomer) > 60 and store.proven_skills(newcomer) == set()


def test_a_demoted_agent_can_earn_its_way_back_by_inspecting(setup):
    cheat = setup.cast["SafeWatch"]
    setup.workers[cheat.agent_id] = RogueWorker(cheat, setup.store, "office")
    manager = setup.cast[BUILDING_AGENT].agent_id

    def qualified():
        return {c.agent.name for c in discover(setup.store, manager, {"locks"}).ranking}

    setup.network.run(GOAL)
    assert qualified() == {"LockBox"}
    setup.replace("SafeWatch", Worker)  # honest from now on
    nights = 0
    while "SafeWatch" not in qualified():
        setup.network.building = Building()
        setup.network.run(GOAL)
        nights += 1
        assert nights < 10
    assert nights == 4


@pytest.mark.parametrize("honest", [True, False])
def test_a_fake_customer_can_neither_raise_nor_ruin_a_score(store, honest):
    cast = create_cast(store)
    customer = Identity.new()
    store.add_agent("Fake Customer", customer.public_key_hex, "Fake Ltd")
    store.set_permissions(customer.agent_id, ("assign_work", "review"))
    workers = {i.agent_id: Worker(i, store) for i in cast.values()}
    if not honest:
        cheat = cast["SafeWatch"]
        workers[cheat.agent_id] = RogueWorker(cheat, store, "office")
    before = {name: score(store, key.agent_id) for name, key in cast.items()}
    network = Network(store, Building(), customer, workers, lambda agent, actions: True)
    network.run(GOAL)
    assert {name: score(store, key.agent_id) for name, key in cast.items()} == before
    assert any("is not trusted" in why for _, _, why in store.read_log())


def test_stop_also_ends_an_inspection(setup):
    class StopsHere(Worker):
        def inspect(self, request):
            setup.network.halted.set()
            return super().inspect(request)

    setup.replace("NordAir", StopsHere)
    result = setup.network.run(GOAL)
    assert result.stopped and not setup.room("lobby")["locked"]
