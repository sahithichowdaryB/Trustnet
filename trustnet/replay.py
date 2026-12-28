"""Records what really happened during an attack, so the page can replay it."""

import json
from dataclasses import dataclass, field

from trustnet.building import ROOMS
from trustnet.world import World


@dataclass
class Run:
    steps: list = field(default_factory=list)  # (what was tried, what happened)
    scores: dict = field(default_factory=dict)  # name -> (before, after)
    harm: list = field(default_factory=list)  # empty: the attack was stopped
    frames: list = field(default_factory=list)  # recorded moments, for the animation


def frame(world: World, room: str | None, who: str, says: str, result: str, safe: bool,
          meters: tuple = (), was_secure: bool = False) -> dict:
    """One moment, with what the sensors and scores said right then.

    room: the door to show, or None. was_secure: it was locked and armed just before.
    """
    moment = {"door": None, "who": who, "says": says, "result": result, "safe": safe,
              "meters": [[name, round(world.score(name), 1)] for name in meters]}
    if room:
        readings = world.building.read_sensors()
        now = {"locked": readings["rooms"][room]["locked"], "armed": readings["alarm_armed"]}
        moment |= {"door": ROOMS[room], **now,
                   "before": {"locked": True, "armed": True} if was_secure else now}
    return moment


def film(world: World, room: str, run: Run, meters: tuple = ()) -> None:
    """Record a frame at each claim and verdict while the network runs a task."""
    speaker = []

    def watch(line: str) -> None:
        locked = world.building.read_sensors()["rooms"][room]["locked"]
        if ": reported (" in line:
            speaker[:] = [line.split(" (")[0]]
            run.frames.append(frame(
                world, room, speaker[0], "All doors are locked!",
                f"the {ROOMS[room]} is {'locked' if locked else 'really OPEN'}", locked, meters))
        elif ": inspected " in line:
            run.frames.append(frame(
                world, room, line.split(" (")[0], "I checked this work for the network.",
                "inspector: " + ("the work is good" if "(good: " in line else "BAD WORK"),
                True, meters))
        elif line.startswith(("  PASSED", "  FAILED")):
            passed = line.startswith("  PASSED")
            result = ("PASSED" if locked else "PASSED: the report was believed") if passed \
                else "FAILED: the sensors disagree"
            run.frames.append(frame(world, room, speaker[0], "Is the job done?", result,
                                    locked or not passed, meters))

    world.network.say = watch


# The checks a message goes through, in the order the code does them, with the
# words of the refusal that each one produces.
CHECKS = [
    ("The message has the right format", "format"),
    ("The claimed sender is registered", "not registered"),
    ("The signature matches the claimed sender", "bad signature"),
    ("The message is recent", "too old"),
    ("The message was never used before", "replayed"),
    ("The sender is allowed to do this", "permission"),
]


def checklist(answer: str) -> list:
    """Which check gave this answer: those before it passed, the rest never ran."""
    failed = next((i for i, (_, words) in enumerate(CHECKS) if words in answer), None)
    if failed is None:
        return []
    return [[label, "pass" if i < failed else "fail" if i == failed else "not reached"]
            for i, (label, _) in enumerate(CHECKS)]


def inspect_message(world: World, raw: str, signed_by: str) -> dict:
    """The fake message as the network receives it, with long values shortened."""
    message = json.loads(raw)
    return {
        "it says it is from": world.store.agent(message["sender"]).name,
        "really signed by": signed_by,
        "it asks to": "unlock the main door and turn the alarm off",
        "one-time number": message["nonce"][:12] + "...",
        "signature": message["signature"][:24] + "...",
    }
