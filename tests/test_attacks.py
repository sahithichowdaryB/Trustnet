import pytest

from trustnet.attacks import ATTACKS, UnprotectedNetwork, World
from trustnet.network import Network


@pytest.fixture(scope="module")
def runs():
    return {(name, on): attack(on)
            for name, (_, attack) in ATTACKS.items() for on in (False, True)}


@pytest.mark.parametrize("name", list(ATTACKS))
def test_every_attack_works_with_defences_off(runs, name):
    assert runs[name, False].harm


@pytest.mark.parametrize("name", ["impersonation", "reviews", "bad-work"])
def test_three_attacks_are_stopped_with_defences_on(runs, name):
    assert runs[name, True].harm == []


def test_forgery_penalises_nobody_but_an_honest_signature_does(runs):
    scores = runs["impersonation", True].scores
    assert scores["SafeWatch"][0] == scores["SafeWatch"][1]
    assert scores["QuickFix Security"] == (50, 25)


def test_fake_reviews_change_no_score(runs):
    old, new = runs["reviews", True].scores["QuickFix Security"]
    assert old == new == 50


def test_bad_work_costs_the_agent(runs):
    old, new = runs["bad-work", True].scores["SafeWatch"]
    assert new < old


def test_trust_farming_partly_gets_through(runs):
    """An honest result: the attacker is chosen and stays first, the door is caught."""
    harm = runs["trust", True].harm
    assert harm == ["the attacker was chosen for the important job",
                    "the attacker still ranks first afterwards"]


def test_the_live_network_has_no_switch_for_defences():
    network = World(True).network
    assert type(network) is Network
    assert not isinstance(network, UnprotectedNetwork)
    assert not any("defen" in name or "protect" in name for name in vars(network))


def test_animation_frames_show_what_really_happened(runs):
    for name in ("impersonation", "bad-work"):
        assert not all(f["safe"] for f in runs[name, False].frames)
        assert runs[name, True].frames[-1]["safe"]
    assert [f["locked"] for f in runs["impersonation", False].frames] == [False] * 4
    assert [f["locked"] for f in runs["impersonation", True].frames] == [True] * 4
    # The second locks agent finishes the job and is first choice from then on.
    caught = runs["bad-work", True].frames
    assert [f["who"] for f in caught] == ["SafeWatch", "SafeWatch", "LockBox", "LockBox", "LockBox"]
    assert caught[-1]["result"] == "LockBox is now first choice" and caught[-1]["locked"]


@pytest.mark.parametrize("name", list(ATTACKS))
@pytest.mark.parametrize("defences_on", [False, True])
def test_every_attack_has_an_animation_matching_its_result(runs, name, defences_on):
    run = runs[name, defences_on]
    assert run.frames
    assert run.frames[-1]["safe"] == (not run.harm)  # how it ends


def test_review_animation_shows_the_score_climbing_only_without_defences(runs):
    off = [f["meters"][0][1] for f in runs["reviews", False].frames]
    on = [f["meters"][0][1] for f in runs["reviews", True].frames]
    assert off == sorted(off) and off[-1] == 77.8
    assert set(on) == {50.0}


def test_impersonation_shows_which_check_caught_each_trick(runs):
    caught = []
    for moment in runs["impersonation", True].frames:
        caught += [label for label, result in moment["checks"] if result == "fail"]
    assert caught == ["The signature matches the claimed sender"] * 2 + [
        "The message was never used before", "The sender is allowed to do this"]
    assert runs["impersonation", True].frames[0]["message"]["it says it is from"] == "SafeWatch"
