import pytest

from trustnet.demos import vouching


def test_good_newcomer_rises_and_sponsor_keeps_its_score():
    scores = vouching(True).scores
    assert scores["FreshGuard"] == (50, pytest.approx(71.43, abs=0.01))
    assert scores["Sentinel"] == (80, 80)


def test_bad_newcomer_costs_its_sponsor():
    scores = vouching(False).scores
    assert scores["FreshGuard"][1] < 50
    assert scores["Sentinel"] == (80, pytest.approx(66.67, abs=0.01))
