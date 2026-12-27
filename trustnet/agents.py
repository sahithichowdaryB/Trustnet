"""The fictional cast. Run `python -m trustnet.agents` to see discovery."""

from trustnet.building import Building
from trustnet.discovery import discover
from trustnet.identity import Identity
from trustnet.storage import Store

HISTORY = "demo starting history"
BUILDING_AGENT = "Building Agent"

# The skills the Building agent looks for in each subtask.
CLIMATE_SKILLS = {"temperature", "server_cooling"}
SECURITY_SKILLS = {"occupancy", "lights", "locks", "alarm"}

# name, owner, skills, permissions, skill used in each past good job, past failures
CAST = [
    (BUILDING_AGENT, "Harbor House", (), ("assign_work",), (), 0),
    ("EcoTemp", "EcoTemp Ltd", ("temperature", "server_cooling"), ("propose_action",),
     ("temperature", "server_cooling", "temperature", "server_cooling"), 0),
    ("NordAir", "NordAir GmbH", ("temperature", "server_cooling"), ("propose_action",),
     ("temperature", "temperature", "temperature"), 0),
    ("SafeWatch", "SafeWatch Security", ("occupancy", "lights", "locks", "alarm"),
     ("propose_action",), ("occupancy", "lights", "locks", "alarm", "locks", "alarm"), 1),
    ("Sentinel", "Sentinel Services", ("occupancy", "lights", "locks", "alarm"),
     ("propose_action",), ("occupancy", "lights", "locks"), 0),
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
