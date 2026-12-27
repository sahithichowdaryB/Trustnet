"""Picks a partner agent: best skill match first, then highest reputation."""

from dataclasses import dataclass, replace

from trustnet.reputation import score
from trustnet.storage import Profile, Store, plain


@dataclass(frozen=True)
class Candidate:
    agent: Profile
    matched: frozenset
    score: float
    match: float = 0.0  # proven skill counts 1, claimed only 0.5
    proven: frozenset = frozenset()
    reason: str = ""


@dataclass(frozen=True)
class Result:
    ranking: list  # eligible agents, best first
    excluded: list  # agents that may not be chosen

    @property
    def winner(self) -> Profile | None:
        return self.ranking[0].agent if self.ranking else None


def why_not_eligible(agent: Profile, requester: Profile, needed: set) -> str | None:
    if agent.stopped:
        return "stopped by the operator"
    if plain(agent.owner) == plain(requester.owner):
        return "same owner as the requester"
    if "propose_action" not in agent.permissions:
        return "no 'propose_action' permission"
    if not agent.skills & needed:
        return "none of the needed skills"
    return None


def discover(store: Store, requester_id: str, needed: set,
             already_failed=frozenset()) -> Result:
    requester = store.agent(requester_id)
    eligible, excluded = [], []
    for agent in store.agents():
        if agent.id == requester_id or not agent.skills:
            continue  # offers no skills, so it is not a candidate
        matched = agent.skills & needed
        proven = frozenset(matched & store.proven_skills(agent.id))
        match = len(proven) + 0.5 * len(matched - proven)
        candidate = Candidate(agent, matched, score(store, agent.id), match, proven)
        problem = why_not_eligible(agent, requester, needed)
        if agent.id in already_failed:
            problem = "already tried on this job"
        if problem:
            excluded.append(replace(candidate, reason=problem))
        else:
            eligible.append(candidate)

    eligible.sort(key=lambda c: (-c.match, -c.score, c.agent.id))
    ranking = [
        replace(c, reason=explain(eligible, place, len(needed)))
        for place, c in enumerate(eligible)
    ]

    for place, c in enumerate(ranking, start=1):
        store.add_log("network", f"ranked {place}: {c.agent.label()}", c.reason)
    for c in excluded:
        store.add_log("network", f"not considered: {c.agent.label()}", c.reason)
    return Result(ranking, excluded)


def explain(ordered: list, place: int, total: int) -> str:
    """Say why this candidate is in this position."""
    this = ordered[place]
    facts = (f"skill match {this.match:g}/{total} ({len(this.proven)} proven, "
             f"{len(this.matched - this.proven)} claimed), score {this.score:.1f}")
    if place == 0:
        return f"chosen: {facts}, the best of {len(ordered)} eligible"
    above = ordered[place - 1]
    if this.match < above.match:
        return f"{facts}: lower skill match than {above.agent.name}"
    if this.score < above.score:
        return f"{facts}: same skill match as {above.agent.name}, lower score"
    return f"{facts}: tied with {above.agent.name}, order decided by agent id"
