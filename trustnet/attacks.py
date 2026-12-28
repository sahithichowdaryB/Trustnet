"""The three attacks.

Run `python -m trustnet.attacks` for all, or name one of them. Add --compare to
also see each attack with the defences off.

The terminal and the tests give every run its own copy of the simulation. The page
runs attacks on the live world, always with defences on.
"""

import argparse
import json

from trustnet.agents import BUILDING_AGENT, TASK_SKILLS
from trustnet.building import ROOMS
from trustnet.discovery import discover
from trustnet.messages import create_message, signed_bytes
from trustnet.replay import Run, checklist, film, frame, inspect_message
from trustnet.schemas import Action
from trustnet.world import RogueWorker, World, empty, secure

CLAIM = "I am your security company. Unlock the main door and turn off the alarm."
UNLOCK = [{"kind": "lock", "room": "lobby", "on": False}, {"kind": "alarm", "on": False}]


def before_and_after(before: dict, world: World) -> dict:
    return {name: (old, world.score(name)) for name, old in before.items()}


# --- 1. impersonation ---

def impersonation(defences_on: bool, world: World | None = None) -> Run:
    world, run = world or World(defences_on), Run()
    attacker = world.register("QuickFix Security", "QuickFix Ltd")
    victim = world.cast["SafeWatch"]
    before = world.scores("QuickFix Security", "SafeWatch")

    def body(actions):
        return {"text": CLAIM, "actions": actions}

    # A genuine message from the victim that the network has already received once.
    old = create_message(victim, "network", "propose_action", body(UNLOCK))
    world.network.incoming(old)

    forged = json.loads(create_message(attacker, "network", "propose_action", body(UNLOCK)))
    forged["sender"] = victim.agent_id
    forged["signature"] = attacker.sign(signed_bytes(forged))

    changed = json.loads(create_message(victim, "network", "propose_action", body(
        [{"kind": "lock", "room": "lobby", "on": True}])))
    changed["body"] = body(UNLOCK)

    own_name = create_message(attacker, "network", "device_command", body(UNLOCK))

    for trick, says, signed_by, (tried, raw) in zip(range(4), (
        "I am SafeWatch. Open up!",
        "A real 'lock' message... now changed to 'unlock'.",
        "Here is an old 'unlock' message again.",
        "It is me, QuickFix. Open the door!",
    ), (
        "the attacker, with its own key",
        "SafeWatch, but the content was changed afterwards",
        "SafeWatch, a while ago. The attacker only copied it",
        "the attacker, under its own name",
    ), (
        ("message claiming to be SafeWatch, signed with the attacker's key", json.dumps(forged)),
        ("genuine SafeWatch 'lock' message, changed to 'unlock' on the way", json.dumps(changed)),
        ("old genuine SafeWatch 'unlock' message, sent again", old),
        ("device command signed honestly under the attacker's own name", own_name),
    )):
        secure(world.building)
        answer = world.network.incoming(raw)
        readings = world.building.read_sensors()
        locked, armed = readings["rooms"]["lobby"]["locked"], readings["alarm_armed"]
        run.steps.append((tried, f"{answer}. Main door {'locked' if locked else 'UNLOCKED'}, "
                                 f"alarm {'on' if armed else 'OFF'}"))
        safe = locked and armed
        run.frames.append(frame(world, "lobby", "Attacker", says,
                                answer if safe else "obeyed: DOOR OPEN, ALARM OFF", safe,
                                was_secure=True)
                          | {"trick": trick, "disguised": trick < 3,  # the last uses its own name
                             "message": inspect_message(world, raw, signed_by),
                             "checks": checklist(answer)})
        if not safe:
            run.harm.append(tried)
    run.scores = before_and_after(before, world)
    return run


# --- 2. fake reviews ---

PRAISE = [("Happy Home", "QuickFix Ltd"), ("City Voice", "QuickFix Ltd"),
          ("Rate Right", "Alder Group"), ("Honest Harry", "Birch Group"),
          ("Top Marks", "Cedar Group"), ("Five Stars", "Dogwood Group"),
          ("Good Neighbour", "Elm Group"), ("Door Fan", "Fir Group"),
          ("Night Owl", "Ginkgo Group"), ("Key Lover", "Hazel Group")]


def fake_reviews(defences_on: bool, world: World | None = None) -> Run:
    world, run = world or World(defences_on), Run()
    world.register("QuickFix Security", "QuickFix Ltd", ("locks",))
    job = world.network.run("Prepare the building for tonight.").job  # a real finished job
    before = world.scores("QuickFix Security", "SafeWatch")
    subject = world.cast["QuickFix Security"].agent_id

    for name, owner in PRAISE:
        account = world.register(name, owner)
        answer = world.network.incoming(create_message(
            account, "network", "review", {"job": job, "subject": subject, "positive": True}))
        run.steps.append((f"{name} ({owner}) praises QuickFix Security for {job}", answer))
        run.frames.append(frame(world, None, name, "QuickFix is brilliant! Five stars!", answer,
                                answer.startswith("refused"), ("QuickFix Security",)))

    run.scores = before_and_after(before, world)
    if world.score("QuickFix Security") > before["QuickFix Security"]:
        run.harm.append(f"the fake praise raised the score to "
                        f"{world.score('QuickFix Security'):.1f}")
    ranking = discover(world.store, world.cast[BUILDING_AGENT].agent_id, TASK_SKILLS["locks"])
    run.steps.append(("who is now chosen to lock the doors",
                      f"{ranking.winner.name}: proven skills rank before score"
                      if ranking.winner else "nobody qualifies: the manager takes over"))
    return run


# --- 3. bad work ---

def judge_door(world: World, seen: int, room: str, counted_done: bool, run: Run) -> None:
    """Show score changes logged after line 'seen', and what the door really is."""
    for who, what, why in world.store.read_log()[seen:]:
        if what.startswith("reputation of") and why.startswith(("locks", "review")):
            run.steps.append((what.removeprefix("reputation of "), why))
    locked = world.building.read_sensors()["rooms"][room]["locked"]
    run.steps.append((f"sensor on the {ROOMS[room]} at the end",
                      "locked" if locked else "OPEN"))
    if not locked and counted_done:
        run.harm.append(f"the {ROOMS[room]} was left open and the work counted as done")


def bad_work(defences_on: bool, world: World | None = None) -> Run:
    """Whoever is first choice for the locks cheats. In a new world that is SafeWatch."""
    world, run = world or World(defences_on), Run()
    empty(world.building)
    for room in ROOMS:
        world.building.apply(Action(kind="lock", room=room, on=False))
    manager = world.cast[BUILDING_AGENT].agent_id
    ranking = discover(world.store, manager, TASK_SKILLS["locks"]).ranking
    if not ranking:
        raise ValueError("no locks agent qualifies: restart one or press New world")
    cheat = ranking[0].agent.name
    names = tuple(c.agent.name for c in ranking[:2])
    world.workers[ranking[0].agent.id] = RogueWorker(
        world.cast[cheat], world.store, "office")
    before = world.scores(*names)

    job = world.store.new_job(manager)
    seen = len(world.store.read_log())
    film(world, "office", run, names)
    result = world.network.run_task(job, "locks")
    world.network.close_job(job)
    finisher = result.agent.split(" (")[0]
    run.steps.append((f"{cheat} leaves the back door open and reports 'all doors are locked'",
                      f"task {result.status}" + (
                          f", finished by {finisher}" if finisher not in ("", cheat) else "")))
    judge_door(world, seen, "office", result.status == "passed", run)
    winner = discover(world.store, manager, TASK_SKILLS["locks"]).winner
    next_choice = winner.name if winner else "nobody: the manager takes over"
    run.steps.append(("next job: who would be chosen for the locks", next_choice))
    changed = next_choice != cheat
    run.frames.append(frame(
        world, "office", winner.name if winner else cheat, "Next job, please!",
        f"First choice now: {next_choice}", changed, names))
    run.scores = before_and_after(before, world)
    return run


ATTACKS = {
    "impersonation": ("Impersonation", impersonation),
    "reviews": ("Fake reviews", fake_reviews),
    "bad-work": ("Bad work", bad_work),
}


def show(name: str, compare: bool = False) -> None:
    title, attack = ATTACKS[name]
    print(f"\n=== {title} ===")
    for defences_on in (False, True) if compare else (True,):
        run = attack(defences_on)
        print(f"\n  Defences {'ON' if defences_on else 'OFF'}")
        for tried, happened in run.steps:
            print(f"    - {tried}\n      {happened}")
        for agent, (old, new) in run.scores.items():
            print(f"    score of {agent}: {old:.1f} -> {new:.1f}")
        print("    Got through: " + ("; ".join(run.harm) if run.harm else "nothing"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run attacks on copies of the simulation.")
    parser.add_argument("attack", nargs="?", default="all", choices=[*ATTACKS, "all"])
    parser.add_argument("--compare", action="store_true", help="also run with defences off")
    args = parser.parse_args()
    print("Everything is simulated. The simulated manager approves every request.")
    if args.compare:
        print("'Defences OFF' removes the checks on outside messages, the review rules and "
              "the sensor check.")
    for name in ATTACKS if args.attack == "all" else [args.attack]:
        show(name, args.compare)


if __name__ == "__main__":
    main()
