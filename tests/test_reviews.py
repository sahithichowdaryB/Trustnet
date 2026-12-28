import pytest

from trustnet.identity import Identity
from trustnet.reputation import add_review, score


def add(store, name, owner=None, trusted=False):
    some_id = store.add_agent(name, Identity.new().public_key_hex, owner or f"{name} Ltd")
    store.set_trusted(some_id, trusted)
    return some_id


def finished_job(store, *agents):
    job = store.new_job(agents[0])
    for agent in agents[1:]:
        store.add_participant(job, agent)
    store.finish_job(job)
    return job


@pytest.fixture
def pair(store):
    return add(store, "Boss", trusted=True), add(store, "Worker")


def test_review_adds_a_quarter_times_the_weight(store, pair):
    boss, worker = pair
    job = finished_job(store, boss, worker)
    assert add_review(store, boss, worker, job, True)[0]
    assert score(store, worker) == pytest.approx(100 * 1.25 / 2.25)


def test_new_account_has_weight_zero(store, pair):
    boss, worker = pair
    job = finished_job(store, boss, worker)
    assert add_review(store, worker, boss, job, False)[0]
    assert score(store, boss) == 50


@pytest.mark.parametrize("case, why", [
    ("unfinished", "no finished job"),
    ("outsider", "taken part"),
    ("same owner", "same owner"),
    ("twice", "already reviewed"),
])
def test_reviews_that_do_not_count(store, pair, case, why):
    boss, worker = pair
    job = finished_job(store, boss, worker)
    reviewer = boss
    if case == "unfinished":
        job = store.new_job(boss)
        store.add_participant(job, worker)
    elif case == "outsider":
        reviewer = add(store, "Stranger", trusted=True)
    elif case == "same owner":
        store.db.execute("UPDATE agents SET owner = ? WHERE id = ?", ("boss-ltd", worker))
    else:
        add_review(store, boss, worker, job, True)
    before = score(store, worker)
    accepted, reason = add_review(store, reviewer, worker, job, True)
    assert not accepted and why in reason
    assert score(store, worker) == before
