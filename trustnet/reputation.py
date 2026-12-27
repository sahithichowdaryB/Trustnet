"""Scores are always calculated from stored events, never edited directly."""

from trustnet.storage import Store, plain

REVIEW_AMOUNT = 0.25
VOUCH_AMOUNT = 0.5
VOUCH_MIN_SCORE = 60
VOUCH_WATCHED_JOBS = 3


def score(store: Store, agent: str) -> float:
    """100 * good / (good + bad). Both start at 1, so a newcomer scores 50."""
    good = bad = 1.0
    for kind, amount, _reason in store.events(agent):
        if kind == "good":
            good += amount
        else:
            bad += amount
    return 100 * good / (good + bad)


def add(store: Store, agent: str, kind: str, amount: float, reason: str,
        source: str, skill: str | None = None, job: str | None = None) -> None:
    """Store one event and log how the score moved."""
    before = score(store, agent)
    store.add_event(agent, kind, amount, reason, skill, source, job)
    store.add_log("network", f"reputation of {store.agent(agent).label()}",
                  f"{reason}: score {before:.1f} -> {score(store, agent):.1f}")


def has_verified_work(store: Store, agent: str) -> bool:
    return store.count_events(agent, "work", "good") > 0


def record_work(store: Store, agent: str, passed: bool, reason: str,
                skills=(), job: str | None = None) -> None:
    """Verified work adds 1 to good. Failed work adds double, 2, to bad."""
    skills = [skills] if isinstance(skills, str) else sorted(skills)
    add(store, agent, "good" if passed else "bad", 1 if passed else 2, reason,
        "work", " ".join(skills) or None, job)
    if not passed:
        penalise_sponsor(store, agent)


def penalise(store: Store, agent: str, reason: str) -> None:
    """A known agent sent a forbidden command: 2 to bad."""
    add(store, agent, "bad", 2, f"forbidden command: {reason}", "penalty")


# --- reviews ---

def review_weight(store: Store, reviewer: str) -> int:
    """0 for a new account. 1 for a trusted starting agent or after verified work."""
    return 1 if store.agent(reviewer).trusted or has_verified_work(store, reviewer) else 0


def add_review(store: Store, reviewer: str, subject: str, job: str,
               positive: bool) -> tuple[bool, str]:
    """reviewer must already be proven by a signature. Returns (accepted, why)."""
    writer, about = store.agent(reviewer), store.agent(subject)
    problem = None
    if about is None:
        problem = "the reviewed agent is not registered"
    elif plain(writer.owner) == plain(about.owner):
        problem = "reviewer and reviewed agent have the same owner"
    elif not store.job_is_finished(job):
        problem = "there is no finished job with this number"
    elif not (store.took_part(job, reviewer) and store.took_part(job, subject)):
        problem = "both must have taken part in the job"
    elif not store.use_review(job, reviewer):
        problem = "this reviewer already reviewed this job"
    if problem:
        store.add_log("network", f"refused a review by {writer.label()}", problem)
        return False, problem

    weight = review_weight(store, reviewer)
    why = f"review by {writer.name} on {job}, weight {weight}"
    add(store, subject, "good" if positive else "bad", REVIEW_AMOUNT * weight, why,
        "review", job=job)
    return True, why


# --- vouching ---

def vouch(store: Store, sponsor: str, newcomer: str) -> tuple[bool, str]:
    """sponsor must already be proven by a signature. Returns (accepted, why)."""
    who, whom = store.agent(sponsor), store.agent(newcomer)
    problem = None
    if whom is None:
        problem = "the newcomer is not registered"
    elif plain(who.owner) == plain(whom.owner):
        problem = "sponsor and newcomer have the same owner"
    elif not (who.trusted or (has_verified_work(store, sponsor)
                              and score(store, sponsor) >= VOUCH_MIN_SCORE)):
        problem = f"sponsor needs verified work and a score of {VOUCH_MIN_SCORE}, or trust"
    elif any(store.count_events(newcomer, source) for source in ("history", "work")):
        problem = "this agent is not a newcomer"
    elif not store.add_vouch(newcomer, sponsor):
        problem = "this newcomer already has a sponsor"
    if problem:
        store.add_log("network", f"refused a vouch by {who.label()}", problem)
        return False, problem

    why = f"{who.name} vouched for {whom.name}"
    add(store, newcomer, "good", VOUCH_AMOUNT, why, "vouch")
    return True, why


def penalise_sponsor(store: Store, newcomer: str) -> None:
    """The sponsor loses 1, once, if the newcomer fails one of its first 3 jobs."""
    sponsor = store.unpenalised_sponsor(newcomer)
    if sponsor and store.count_events(newcomer, "work") <= VOUCH_WATCHED_JOBS:
        store.mark_sponsor_penalised(newcomer)
        add(store, sponsor, "bad", 1,
            f"vouched for {store.agent(newcomer).name}, who failed an early job", "vouch")
