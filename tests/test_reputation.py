import pytest

from trustnet.agents import BUILDING_AGENT, HISTORY, TASK_SKILLS, create_cast
from trustnet.discovery import discover
from trustnet.reputation import record_work, score


@pytest.fixture
def cast(store):
    return {name: identity.agent_id for name, identity in create_cast(store).items()}


def test_starting_histories_differ_and_are_labelled(store, cast):
    expected = {"EcoTemp": 87.5, "NordAir": 85.7, "Sentinel": 83.3, "SafeWatch": 70,
                "LockBox": 66.7, "Watchman": 80}
    assert {n: round(score(store, cast[n]), 1) for n in expected} == expected
    assert {reason for _, _, reason in store.events(cast["SafeWatch"])} == {HISTORY}
    assert any(HISTORY in why for _, _, why in store.read_log())


def test_good_work_adds_one_and_failed_work_adds_two(store, cast):
    record_work(store, cast["NordAir"], True, "job passed", "server_cooling")
    assert score(store, cast["NordAir"]) == pytest.approx(100 * 7 / 8)
    record_work(store, cast["NordAir"], False, "job failed", "temperature")
    assert score(store, cast["NordAir"]) == pytest.approx(100 * 7 / 10)


def test_only_good_work_proves_a_skill(store, cast):
    record_work(store, cast["LockBox"], False, "job failed", "alarm")
    assert store.proven_skills(cast["LockBox"]) == {"locks"}
    record_work(store, cast["LockBox"], True, "job passed", "alarm")
    assert store.proven_skills(cast["LockBox"]) == {"locks", "alarm"}


def test_every_task_has_two_agents_from_different_owners(store, cast):
    wanted = {"climate": ["EcoTemp", "NordAir"], "server_cooling": ["NordAir", "EcoTemp"],
              "lights": ["Sentinel", "Watchman"], "locks": ["SafeWatch", "LockBox"],
              "alarm": ["Watchman", "Sentinel"]}
    for task, names in wanted.items():
        result = discover(store, cast[BUILDING_AGENT], TASK_SKILLS[task])
        assert [c.agent.name for c in result.ranking] == names
        assert len({c.agent.owner for c in result.ranking}) == 2
        assert result.ranking[0].reason.startswith("chosen")


def test_success_counts_only_for_the_skill_used_but_failure_counts_for_all(store, cast):
    agent = cast["SafeWatch"]
    for _ in range(10):
        record_work(store, agent, True, "easy job", "blinds")
    assert score(store, agent) >= 85 and score(store, agent, {"locks"}) == pytest.approx(70)
    record_work(store, agent, False, "blinds job failed")
    assert score(store, agent, {"locks"}) < 70
