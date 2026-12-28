"""Scores are always calculated from stored events, never edited directly."""

from trustnet.storage import Store, plain

REVIEW_AMOUNT = 0.25
INSPECTION_AMOUNT = 0.25


def score(store: Store, agent: str, skills=None) -> float:
    """100 * good / (good + bad). Both start at 1, so a newcomer scores 50.

    With skills, it is the score for that work: success at other work is left out.
    """
    good = bad = 1.0
    for kind, amount, _reason in store.events(agent, skills):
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
    """Verified work adds 1 to good. Failed work adds double, 2, to bad.

    A job ordered by a customer the operator does not trust changes no score, so
    nobody can invent a customer to raise a friend or to ruin a rival.
    """
    if job and not store.customer_is_trusted(job):
        store.add_log("network", f"not counted for {store.agent(agent).label()}",
                      f"the customer of {job} is not trusted")
        return
    skills = [skills] if isinstance(skills, str) else sorted(skills)
    add(store, agent, "good" if passed else "bad", 1 if passed else 2, reason,
        "work", " ".join(skills) or None, job)


def record_inspection(store: Store, inspector: str, correct: bool, reason: str,
                      skills, job: str) -> None:
    """A correct inspection adds a little. A wrong one costs as much as failed work."""
    if not store.customer_is_trusted(job):
        return
    add(store, inspector, "good" if correct else "bad", INSPECTION_AMOUNT if correct else 2,
        reason, "inspection", " ".join(sorted(skills)) if correct else None, job)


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
    elif not store.customer_is_trusted(job):
        problem = "the customer of this job is not trusted"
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
        "review", skill=store.work_skills(job, subject), job=job)
    return True, why
