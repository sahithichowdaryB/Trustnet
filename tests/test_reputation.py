import pytest

from trustnet.agents import BUILDING_AGENT, HISTORY, TASK_SKILLS, create_cast
from trustnet.discovery import discover
from trustnet.reputation import record_work, score


@pytest.fixture
def cast(store):
    return {name: identity.agent_id for name, identity in create_cast(store).items()}


def test_starting_histories_differ_and_are_labelled(store, cast):
    names = ("EcoTemp", "NordAir", "SafeWatch", "Sentinel")  # Watchman is at 75
    assert [score(store, cast[n]) for n in names] == [pytest.approx(83.33, abs=0.01), 80, 70, 80]
    assert {reason for _, _, reason in store.events(cast["SafeWatch"])} == {HISTORY}
    assert any(HISTORY in why for _, _, why in store.read_log())


def test_good_work_adds_one_and_failed_work_adds_two(store, cast):
    record_work(store, cast["NordAir"], True, "job passed", "server_cooling")
    assert score(store, cast["NordAir"]) == pytest.approx(100 * 5 / 6)
    record_work(store, cast["NordAir"], False, "job failed", "temperature")
    assert score(store, cast["NordAir"]) == pytest.approx(100 * 5 / 8)


def test_only_good_work_proves_a_skill(store, cast):
    record_work(store, cast["NordAir"], False, "job failed", "temperature")
    assert store.proven_skills(cast["NordAir"]) == {"server_cooling"}
    record_work(store, cast["NordAir"], True, "job passed", "temperature")
    assert store.proven_skills(cast["NordAir"]) == {"server_cooling", "temperature"}


def test_each_task_has_its_own_agent_and_only_locks_has_two(store, cast):
    wanted = {"climate": ["EcoTemp"], "server_cooling": ["NordAir"], "lights": ["Sentinel"],
              "locks": ["SafeWatch", "LockBox"], "alarm": ["Watchman"]}
    for task, names in wanted.items():
        result = discover(store, cast[BUILDING_AGENT], TASK_SKILLS[task])
        assert [c.agent.name for c in result.ranking] == names
        assert result.ranking[0].reason.startswith("chosen")


def test_success_counts_only_for_the_skill_used_but_failure_counts_for_all(store, cast):
    agent = cast["SafeWatch"]
    for _ in range(10):
        record_work(store, agent, True, "easy job", "blinds")
    assert score(store, agent) >= 85 and score(store, agent, {"locks"}) == pytest.approx(70)
    record_work(store, agent, False, "blinds job failed")
    assert score(store, agent, {"locks"}) < 70
