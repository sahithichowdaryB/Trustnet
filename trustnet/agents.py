"""The fictional cast and what the agents do.

Run `python -m trustnet.agents` to see discovery.
"""

from trustnet.building import Building
from trustnet.discovery import discover
from trustnet.identity import Identity, OwnerKey, RunningKey
from trustnet.messages import create_message
from trustnet.rules import TASKS, may_be_occupied, receive, unmet
from trustnet.storage import Store

HISTORY = "demo starting history"
BUILDING_AGENT = "Building Agent"

# The skill the Building agent looks for in each task. Every task has two agents from
# different owners: scores decide who works, and the other one inspects the result.
TASK_SKILLS = {task: {"temperature" if task == "climate" else task} for task in TASKS}

WORKER = ("propose_action", "review")

# name, owner, skills, permissions, skill used in each past good job, past failures
CAST = [
    (BUILDING_AGENT, "Harbor House", (), ("assign_work", "review"), (), 0),
    ("EcoTemp", "EcoTemp Ltd", ("temperature", "server_cooling"), WORKER,
     ("temperature",) * 4 + ("server_cooling",) * 2, 0),
    ("NordAir", "NordAir GmbH", ("temperature", "server_cooling"), WORKER,
     ("server_cooling",) * 3 + ("temperature",) * 2, 0),
    ("Sentinel", "Sentinel Services", ("lights", "alarm"), WORKER,
     ("lights",) * 3 + ("alarm",), 0),
    ("SafeWatch", "SafeWatch Security", ("locks",), WORKER, ("locks",) * 6, 1),
    ("LockBox", "LockBox Ltd", ("locks",), WORKER, ("locks",) * 5, 1),
    ("Watchman", "Watchman Co", ("alarm", "lights"), WORKER,
     ("alarm",) * 2 + ("lights",), 0),
]


def create_cast(store: Store, new_identity=lambda name: Identity.new(),
                owners: dict | None = None) -> dict:
    """The operator registers the starting agents. Returns name -> RunningKey.

    owners, if given, is filled with agent id -> OwnerKey.
    """
    identities = {}
    for name, owner, skills, permissions, good_jobs, failures in CAST:
        identity = new_identity(name)
        owner_key = OwnerKey(identity)
        identities[name] = RunningKey(owner_key)
        if owners is not None:
            owners[identity.agent_id] = owner_key
        if store.agent(identity.agent_id):
            continue  # already registered by an earlier run
        new_id = store.add_agent(name, identity.public_key_hex, owner, skills)
        store.set_permissions(new_id, permissions)
        store.set_trusted(new_id, True)
        store.require_credential(new_id)
        for skill in good_jobs:
            store.add_event(new_id, "good", 1, HISTORY, skill)
        for _ in range(failures):
            store.add_event(new_id, "bad", 2, HISTORY)
        if good_jobs or failures:
            store.add_log("operator", f"added history for {store.agent(new_id).label()}",
                          f"{HISTORY}: {len(good_jobs)} good, {failures} failed")
    return identities


class Worker:
    """An honest agent. It only reads the offer and answers with signed messages."""

    # temperatures it chooses: empty room, room in use, server room
    EMPTY_C, IN_USE_C, SERVER_C = 17.0, 21.0, 20.0

    def __init__(self, identity: Identity, store: Store):
        self.identity = identity
        self.store = store

    def accept(self, offer: str) -> tuple[str, dict]:
        """Check the job offer. Returns (signed reply, what was offered)."""
        body = receive(offer, self.store, recipient=self.identity.agent_id).body
        return self._send("accept_job", {"job": body["job"]}), body

    def propose(self, offer: dict) -> str:
        actions = self.actions(offer["task"], offer["readings"])
        reason = "; ".join(unmet(offer["task"], offer["readings"]))[:300]
        return self._send("propose_action",
                          {"job": offer["job"], "actions": actions, "reason": reason})

    def report(self, offer: dict) -> str:
        return self._send("report", {"job": offer["job"], "claim": "the task is done"})

    def inspect(self, request: str) -> str:
        """Check another agent's work. Returns a signed verdict."""
        body = receive(request, self.store, recipient=self.identity.agent_id).body
        passed, reason = self.verdict(body["task"], body["readings"])
        return self._send("inspection", {"job": body["job"], "task": body["task"],
                                         "passed": passed, "reason": reason[:300]})

    def verdict(self, task: str, readings: dict) -> tuple[bool, str]:
        problems = unmet(task, readings)
        return not problems, "; ".join(problems) or "everything is as it should be"

    def actions(self, task: str, readings: dict) -> list[dict]:
        """Only the changes that this one task needs."""
        rooms = readings["rooms"]
        if task == "alarm":
            all_empty = not any(may_be_occupied(readings, room) for room in rooms)
            return [{"kind": "alarm", "on": all_empty}] if readings["alarm_armed"] != all_empty else []
        actions = []
        for room, state in rooms.items():
            in_use = may_be_occupied(readings, room)
            if task in ("climate", "server_cooling"):
                if (room == "server_room") != (task == "server_cooling"):
                    continue
                wanted = (self.SERVER_C if room == "server_room"
                          else self.IN_USE_C if in_use else self.EMPTY_C)
                if state["celsius"] != wanted:
                    actions.append({"kind": "temperature", "room": room, "celsius": wanted})
            elif task == "lights":
                if state["light"] != in_use:
                    actions.append({"kind": "light", "room": room, "on": in_use})
            elif state["locked"] == in_use:
                actions.append({"kind": "lock", "room": room, "on": not in_use})
        return actions

    def _send(self, type: str, body: dict) -> str:
        return create_message(self.identity, "network", type, body)


def replace_keys(store: Store, owner: OwnerKey, running: RunningKey) -> None:
    """The operator registers the owner's new key. Old keys stop working at once."""
    store.replace_key(owner.agent_id, owner.replace())
    running.forget()
    store.add_log("operator", f"replaced the keys of {store.agent(owner.agent_id).label()}",
                  "old keys no longer work; the id and reputation stay")


def main() -> None:
    store = Store()
    requester = create_cast(store)[BUILDING_AGENT].agent_id
    print(f"Scores include {HISTORY}. All agents are fictional.")
    for task, needed in TASK_SKILLS.items():
        print(f"\n{task} task needs: {', '.join(needed)}")
        result = discover(store, requester, needed)
        for place, c in enumerate(result.ranking, start=1):
            print(f"  {place}. {c.agent.label()}\n     {c.reason}")
    print("\nSimulated building:")
    readings = Building().read_sensors()
    for room, state in readings["rooms"].items():
        print(f"  {room}: {state}")
    print(f"  alarm armed: {readings['alarm_armed']}")


if __name__ == "__main__":
    main()
