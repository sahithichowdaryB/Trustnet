import pytest

from trustnet.identity import Identity
from trustnet.reputation import add_review, record_work, score, vouch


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
    job = finished_job(store, worker, boss)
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
        store.set_owner(worker, "boss-ltd")
    else:
        add_review(store, boss, worker, job, True)
    before = score(store, worker)
    accepted, reason = add_review(store, reviewer, worker, job, True)
    assert not accepted and why in reason
    assert score(store, worker) == before


def test_vouching_adds_a_half_once(store, pair):
    boss, newcomer = pair
    assert vouch(store, boss, newcomer)[0]
    assert score(store, newcomer) == 60
    other = add(store, "Other", trusted=True)
    assert "already has a sponsor" in vouch(store, other, newcomer)[1]


def test_who_may_vouch(store):
    newcomer = add(store, "New")
    plain_agent = add(store, "Plain")
    assert not vouch(store, plain_agent, newcomer)[0]
    record_work(store, plain_agent, True, "job passed")  # score 66.7 with verified work
    assert vouch(store, plain_agent, newcomer)[0]


def test_no_vouching_for_the_same_owner_or_an_experienced_agent(store, pair):
    boss, worker = pair
    twin = add(store, "Twin", owner="Boss Ltd")
    assert "same owner" in vouch(store, boss, twin)[1]
    record_work(store, worker, True, "job passed")
    assert "not a newcomer" in vouch(store, boss, worker)[1]


@pytest.mark.parametrize("good_jobs_first, penalised", [(0, True), (2, True), (3, False)])
def test_sponsor_pays_only_for_an_early_failure(store, pair, good_jobs_first, penalised):
    boss, newcomer = pair
    vouch(store, boss, newcomer)
    for _ in range(good_jobs_first):
        record_work(store, newcomer, True, "job passed")
    record_work(store, newcomer, False, "job failed")
    assert (score(store, boss) < 50) == penalised


def test_sponsor_pays_only_once(store, pair):
    boss, newcomer = pair
    vouch(store, boss, newcomer)
    record_work(store, newcomer, False, "job failed")
    after_first = score(store, boss)
    record_work(store, newcomer, False, "job failed")
    assert score(store, boss) == after_first


def test_vouch_arrives_as_a_signed_message(store):
    from trustnet.agents import BUILDING_AGENT, create_cast
    from trustnet.building import Building
    from trustnet.messages import create_message
    from trustnet.network import Network

    cast = create_cast(store)
    newcomer = add(store, "New")
    network = Network(store, Building(), cast[BUILDING_AGENT], {}, lambda *_: True)
    raw = create_message(cast["Sentinel"], "network", "vouch", {"newcomer": newcomer})
    assert network.incoming(raw).startswith("accepted")
    assert score(store, newcomer) == 60
