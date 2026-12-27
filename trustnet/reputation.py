"""Scores are always calculated from stored events, never edited directly."""

from trustnet.storage import Store


def score(store: Store, agent: str) -> float:
    """100 * good / (good + bad). Both start at 1, so a newcomer scores 50."""
    good = bad = 1.0
    for kind, amount, _reason in store.events(agent):
        if kind == "good":
            good += amount
        else:
            bad += amount
    return 100 * good / (good + bad)


def record_work(store: Store, agent: str, passed: bool, reason: str,
                skill: str | None = None) -> None:
    """Verified work adds 1 to good. Failed work adds double, 2, to bad."""
    before = score(store, agent)
    store.add_event(agent, "good" if passed else "bad", 1 if passed else 2, reason, skill)
    store.add_log("network", f"reputation of {store.agent(agent).label()}",
                  f"{reason}: score {before:.1f} -> {score(store, agent):.1f}")
