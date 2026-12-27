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
