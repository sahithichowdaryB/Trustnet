import pytest

from trustnet.agents import BUILDING_AGENT, CLIMATE_SKILLS, HISTORY, SECURITY_SKILLS, create_cast
from trustnet.discovery import discover
from trustnet.reputation import record_work, score


@pytest.fixture
def cast(store):
    return {name: identity.agent_id for name, identity in create_cast(store).items()}


def test_starting_histories_differ_and_are_labelled(store, cast):
    names = ("EcoTemp", "NordAir", "SafeWatch", "Sentinel")
    assert [score(store, cast[n]) for n in names] == [pytest.approx(83.33, abs=0.01), 80, 70, 80]
    assert {reason for _, _, reason in store.events(cast["SafeWatch"])} == {HISTORY}
    assert any(HISTORY in why for _, _, why in store.read_log())


def test_good_work_adds_one_and_failed_work_adds_two(store, cast):
    record_work(store, cast["NordAir"], True, "job passed", "server_cooling")
    assert score(store, cast["NordAir"]) == pytest.approx(100 * 5 / 6)
    record_work(store, cast["NordAir"], False, "job failed", "temperature")
    assert score(store, cast["NordAir"]) == pytest.approx(100 * 5 / 8)


def test_only_good_work_proves_a_skill(store, cast):
    record_work(store, cast["NordAir"], False, "job failed", "server_cooling")
    assert store.proven_skills(cast["NordAir"]) == {"temperature"}
    record_work(store, cast["NordAir"], True, "job passed", "server_cooling")
    assert store.proven_skills(cast["NordAir"]) == {"temperature", "server_cooling"}


def test_each_subtask_has_two_candidates_and_reasons(store, cast):
    for needed, first, second in ((CLIMATE_SKILLS, "EcoTemp", "NordAir"),
                                  (SECURITY_SKILLS, "SafeWatch", "Sentinel")):
        result = discover(store, cast[BUILDING_AGENT], needed)
        assert [c.agent.name for c in result.ranking] == [first, second]
        assert result.ranking[0].reason.startswith("chosen")


def test_proven_skills_can_beat_a_higher_score(store, cast):
    best, other = discover(store, cast[BUILDING_AGENT], SECURITY_SKILLS).ranking
    assert (best.agent.name, best.match, other.match) == ("SafeWatch", 4, 3.5)
    assert best.score < other.score
