import pytest

from trustnet.discovery import discover
from trustnet.identity import Identity
from trustnet.reputation import score

CLIMATE = {"climate", "night_mode"}
SENSORS = {"climate", "sensors"}


def add(store, name, owner, skills, good=0, bad=0):
    some_id = store.add_agent(name, Identity.new().public_key_hex, owner, skills)
    store.set_permissions(some_id, ["propose_action"])
    for kind, count in (("good", good), ("bad", bad)):
        for _ in range(count):
            store.add_event(some_id, kind, 1, "test history")
    return some_id


@pytest.fixture
def cast(store):
    return {
        "Manager": add(store, "Building Agent", "House Owner", ()),
        "Alpha": add(store, "Alpha", "Alpha Ltd", ("climate", "night_mode"), good=3),
        "Beta": add(store, "Beta", "Beta Ltd", ("climate", "sensors"), good=5, bad=1),
        "Gamma": add(store, "Gamma", "Gamma Ltd", ("climate", "sensors"), good=1),
    }


def names(result):
    return [c.agent.name for c in result.ranking]


def test_scores_come_from_stored_events(store, cast):
    scores = [score(store, cast[n]) for n in ("Alpha", "Beta", "Gamma")]
    assert scores == [80, 75, pytest.approx(66.67, abs=0.01)]


def test_changing_the_job_changes_the_winner(store, cast):
    assert names(discover(store, cast["Manager"], CLIMATE)) == ["Alpha", "Beta", "Gamma"]
    assert names(discover(store, cast["Manager"], SENSORS)) == ["Beta", "Gamma", "Alpha"]


def test_changing_reputation_changes_the_winner(store, cast):
    assert discover(store, cast["Manager"], SENSORS).winner.name == "Beta"
    store.add_event(cast["Beta"], "bad", 2, "test: failed job")
    assert discover(store, cast["Manager"], SENSORS).winner.name == "Gamma"


def test_every_position_has_a_reason_and_is_logged(store, cast):
    result = discover(store, cast["Manager"], CLIMATE)
    assert result.ranking[0].reason.startswith("chosen")
    assert "lower skill match" in result.ranking[1].reason
    assert "lower score" in result.ranking[2].reason
    logged = [why for who, _, why in store.read_log() if who == "network"]
    assert logged == [c.reason for c in result.ranking]


def test_stopped_agent_is_not_chosen(store, cast):
    store.set_stopped(cast["Alpha"], True)
    result = discover(store, cast["Manager"], CLIMATE)
    assert "Alpha" not in names(result)
    assert result.excluded[0].reason == "stopped by the operator"


def test_agent_with_the_requesters_owner_is_not_chosen(store, cast):
    store.db.execute("UPDATE agents SET owner = ? WHERE id = ?", ("House-owner", cast["Alpha"]))
    result = discover(store, cast["Manager"], CLIMATE)
    assert "Alpha" not in names(result)
    assert result.excluded[0].reason == "same owner as the requester"


def test_agent_without_permission_is_not_chosen(store, cast):
    store.set_permissions(cast["Alpha"], [])
    assert "Alpha" not in names(discover(store, cast["Manager"], CLIMATE))


def test_nobody_is_chosen_when_no_skill_matches(store, cast):
    assert discover(store, cast["Manager"], {"plumbing"}).winner is None


def test_a_proven_skill_can_beat_a_higher_score(store, cast):
    proven = add(store, "Delta", "Delta Ltd", ("lights",), good=3)
    claimed = add(store, "Epsilon", "Epsilon Ltd", ("lights",), good=8)
    store.add_event(proven, "good", 0, "test: did a lighting job", "lights")
    best, other = discover(store, cast["Manager"], {"lights"}).ranking
    assert (best.agent.name, other.agent.id) == ("Delta", claimed)
    assert best.score < other.score


@pytest.mark.parametrize("skill", ["locks", "alarm"])
def test_risky_work_needs_a_proven_skill_and_a_minimum_score(store, cast, skill):
    claimed = add(store, "Delta", "Delta Ltd", (skill,), good=8)  # proven at nothing
    weak = add(store, "Epsilon", "Epsilon Ltd", (skill,), bad=3)
    store.add_event(weak, "good", 1, "test: one good job", skill)
    result = discover(store, cast["Manager"], {skill})
    assert result.winner is None
    why = {c.agent.id: c.reason for c in result.excluded}
    assert "proven" in why[claimed] and "score of 60" in why[weak]


def test_other_work_has_no_minimum(store, cast):
    newcomer = add(store, "Delta", "Delta Ltd", ("lights",))
    assert discover(store, cast["Manager"], {"lights"}).winner.id == newcomer
