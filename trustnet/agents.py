"""The fictional cast and what the agents do.

Run `python -m trustnet.agents` to see discovery.
"""

from trustnet.building import Building
from trustnet.discovery import discover
from trustnet.identity import Identity
from trustnet.messages import create_message
from trustnet.rules import may_be_occupied, receive, unmet
from trustnet.storage import Store

HISTORY = "demo starting history"
BUILDING_AGENT = "Building Agent"

# The skills the Building agent looks for in each subtask.
CLIMATE_SKILLS = {"temperature", "server_cooling"}
SECURITY_SKILLS = {"occupancy", "lights", "locks", "alarm"}
TASK_SKILLS = {"climate": CLIMATE_SKILLS, "security": SECURITY_SKILLS}

WORKER = ("propose_action", "review", "vouch")

# name, owner, skills, permissions, skill used in each past good job, past failures
CAST = [
    (BUILDING_AGENT, "Harbor House", (), ("assign_work", "review", "vouch"),
     (), 0),
    ("EcoTemp", "EcoTemp Ltd", ("temperature", "server_cooling"), WORKER,
     ("temperature", "server_cooling", "temperature", "server_cooling"), 0),
    ("NordAir", "NordAir GmbH", ("temperature", "server_cooling"), WORKER,
     ("temperature", "temperature", "temperature"), 0),
    ("SafeWatch", "SafeWatch Security", ("occupancy", "lights", "locks", "alarm"),
     WORKER, ("occupancy", "lights", "locks", "alarm", "locks", "alarm"), 1),
    ("Sentinel", "Sentinel Services", ("occupancy", "lights", "locks", "alarm"),
     WORKER, ("occupancy", "lights", "locks"), 0),
    ("Watchman", "Watchman Co", ("occupancy", "lights", "locks", "alarm"),
     WORKER, ("occupancy", "locks"), 0),
]


def create_cast(store: Store, new_identity=lambda name: Identity.new()) -> dict:
    """The operator registers the starting agents. Returns name -> Identity."""
    identities = {}
    for name, owner, skills, permissions, good_jobs, failures in CAST:
        identity = new_identity(name)
        identities[name] = identity
        if store.agent(identity.agent_id):
            continue  # already registered by an earlier run
        new_id = store.add_agent(name, identity.public_key_hex, owner, skills)
        store.set_permissions(new_id, permissions)
        store.set_trusted(new_id, True)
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

    def actions(self, task: str, readings: dict) -> list[dict]:
        """Only the changes that are needed. The alarm comes last."""
        actions = []
        for room, state in readings["rooms"].items():
            in_use = may_be_occupied(readings, room)
            if task == "climate":
                wanted = (self.SERVER_C if room == "server_room"
                          else self.IN_USE_C if in_use else self.EMPTY_C)
                if state["celsius"] != wanted:
                    actions.append({"kind": "temperature", "room": room, "celsius": wanted})
            else:
                if state["light"] != in_use:
                    actions.append({"kind": "light", "room": room, "on": in_use})
                if state["locked"] == in_use:
                    actions.append({"kind": "lock", "room": room, "on": not in_use})
        all_empty = not any(may_be_occupied(readings, room) for room in readings["rooms"])
        if task == "security" and readings["alarm_armed"] != all_empty:
            actions.append({"kind": "alarm", "on": all_empty})
        return actions

    def _send(self, type: str, body: dict) -> str:
        return create_message(self.identity, "network", type, body)


def main() -> None:
    store = Store()
    requester = create_cast(store)[BUILDING_AGENT].agent_id
    print(f"Scores include {HISTORY}. All agents are fictional.")
    for title, needed in (("Climate", CLIMATE_SKILLS), ("Security", SECURITY_SKILLS)):
        print(f"\n{title} subtask needs: {', '.join(sorted(needed))}")
        result = discover(store, requester, needed)
        for place, c in enumerate(result.ranking, start=1):
            print(f"  {place}. {c.agent.label()}\n     {c.reason}")
        for c in result.excluded:
            print(f"  -  {c.agent.label()}\n     {c.reason}")
    print("\nSimulated building:")
    readings = Building().read_sensors()
    for room, state in readings["rooms"].items():
        print(f"  {room}: {state}")
    print(f"  alarm armed: {readings['alarm_armed']}")


if __name__ == "__main__":
    main()
