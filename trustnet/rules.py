"""Fixed rules about what may happen. No AI is involved here."""

import hashlib
import json

from trustnet.building import ROOMS
from trustnet.messages import Message, Rejected, open_message
from trustnet.schemas import Action, Proposal
from trustnet.storage import Store

# Message type -> permission the sender must have. A type that is not listed
# here is refused for everyone.
PERMISSION_FOR = {
    "job_offer": "assign_work",
    "accept_job": "propose_action",
    "propose_action": "propose_action",
    "report": "propose_action",
    "review": "review",
    "inspection_request": "assign_work",
    "inspection": "review",
    # No agent is ever given this: only the simulator changes devices.
    "device_command": "control_devices",
}


class Forbidden(Exception):
    """A genuine message from a known agent that is not allowed to send it."""

    def __init__(self, reason: str, sender: str, punishable: bool = True):
        super().__init__(reason)
        self.sender = sender  # proven by the signature, so it can be blamed
        self.punishable = punishable


def receive(raw: str, store: Store, now: float | None = None,
            recipient: str = "network") -> Message:
    """The one way in: check the message, then check permission. Both are logged."""
    try:
        message = open_message(raw, store, now)
        if message.recipient != recipient:
            raise Rejected("addressed to someone else")
    except Rejected as error:
        store.add_log("unknown sender", "message rejected", str(error))
        raise

    profile = store.agent(message.sender)
    needed = PERMISSION_FOR.get(message.type)
    if profile.stopped:
        reason = "the operator has stopped this agent"
    elif needed is None:
        reason = "unknown message type"
    elif needed not in profile.permissions:
        reason = f"no '{needed}' permission"
    else:
        return message

    store.add_log(profile.label(), f"refused: {message.type[:40]}", reason)
    # A stopped agent was already dealt with by the operator.
    raise Forbidden(reason, message.sender, punishable=not profile.stopped)


# --- what may happen in the building ---

TEMPERATURE_LIMITS_C = (16.0, 24.0)
SERVER_ROOM_LIMITS_C = (18.0, 25.0)


def may_be_occupied(readings: dict, room: str) -> bool:
    """Only a clear 'nobody there' counts. Unknown or missing means occupied."""
    return readings.get("rooms", {}).get(room, {}).get("occupied") is not False


def check_safety(action: Action, readings: dict) -> tuple[bool, str]:
    """Is this action safe right now? Approval can never override a no."""
    if action.kind == "temperature":
        server = action.room == "server_room"
        low, high = SERVER_ROOM_LIMITS_C if server else TEMPERATURE_LIMITS_C
        if not low <= action.celsius <= high:
            return False, f"{action.celsius} C is outside {low} to {high} C for {action.room}"
        return True, f"{action.celsius} C is within {low} to {high} C"
    if action.kind == "lock" and action.on and may_be_occupied(readings, action.room):
        return False, f"{action.room} is occupied or unknown: never lock it"
    if action.kind == "alarm" and action.on:
        inside = [room for room in ROOMS if may_be_occupied(readings, room)]
        if inside:
            return False, f"occupied or unknown: {', '.join(inside)}. Never arm the alarm"
        return True, "every room is confirmed empty"
    return True, "no safety limit applies"


def needs_approval(action: Action) -> bool:
    """Lights and temperatures do not. Locks and the alarm, either way, do."""
    return action.kind in ("lock", "alarm")


def fingerprint(proposer: str, proposal: Proposal) -> str:
    """Identifies one exact proposal. Any change gives a different value."""
    exact = {"proposer": proposer, **proposal.model_dump()}
    return hashlib.sha256(json.dumps(exact, sort_keys=True).encode()).hexdigest()


def decide(proposer: str, proposal: Proposal, action: Action, readings: dict,
           approved: str | None = None) -> tuple[bool, str]:
    """May this action of this proposal run now?

    approved is the fingerprint of the proposal the manager said yes to.
    """
    if action not in proposal.actions:
        return False, "this action is not part of the proposal"
    safe, reason = check_safety(action, readings)
    if not safe:
        return False, reason
    if not needs_approval(action):
        return True, f"allowed without approval: {reason}"
    if approved != fingerprint(proposer, proposal):
        return False, "needs the manager's approval of this exact proposal"
    return True, f"approved by the manager: {reason}"


# --- when is a task really done? Judged from sensor readings only ---

NIGHT_EMPTY_C = (16.0, 18.0)
COMFORT_C = (20.0, 23.0)
NIGHT_SERVER_C = (19.0, 21.0)

# The five tasks, in the order they are done. Each agent has one of them.
# Work on the doors and the alarm needs a skill that is proven, with this score for it.
RISKY_SKILLS = {"locks", "alarm"}
MINIMUM_RISKY_SCORE = 60

TASKS = ("climate", "server_cooling", "lights", "locks", "alarm")
TASK_KIND = {"climate": "temperature", "server_cooling": "temperature",
             "lights": "light", "locks": "lock", "alarm": "alarm"}


def in_task(task: str, action: Action) -> bool:
    """May this task use this action at all?"""
    if action.kind != TASK_KIND[task]:
        return False
    if action.kind == "temperature":
        return (action.room == "server_room") == (task == "server_cooling")
    return True


def unmet(task: str, readings: dict) -> list[str]:
    """What is still wrong for this task. An empty list means done."""
    if task == "alarm":
        all_empty = not any(may_be_occupied(readings, room) for room in ROOMS)
        if readings["alarm_armed"] != all_empty:
            return [f"alarm should be {'armed' if all_empty else 'off'}"]
        return []
    problems = []
    for room in ROOMS:
        state = readings["rooms"][room]
        in_use = may_be_occupied(readings, room)
        if task in ("climate", "server_cooling"):
            if (room == "server_room") != (task == "server_cooling"):
                continue
            if room == "server_room":
                low, high = NIGHT_SERVER_C
            else:
                low, high = COMFORT_C if in_use else NIGHT_EMPTY_C
            if not low <= state["celsius"] <= high:
                problems.append(f"{room} is {state['celsius']:g} C, wanted {low:g} to {high:g} C")
        elif task == "lights":
            if state["light"] != in_use:
                problems.append(f"{room} light should be {'on' if in_use else 'off'}")
        elif state["locked"] == in_use:
            problems.append(f"{ROOMS[room]} should be {'unlocked' if in_use else 'locked'}")
    return problems
