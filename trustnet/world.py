"""Copies of the simulation for the attacks, and the bad behaviour they use.

The unprotected network exists only here, for comparison in the terminal: the live
network has no switch that turns a check off.
"""

import json

from trustnet import reputation
from trustnet.agents import BUILDING_AGENT, Worker, create_cast
from trustnet.ai_client import Assistant
from trustnet.building import ROOMS, Building
from trustnet.identity import Identity
from trustnet.network import Network
from trustnet.schemas import Action, Review
from trustnet.storage import Store


class UnprotectedNetwork(Network):
    """For comparison only: it believes what it is told."""

    def incoming(self, raw: str, now: float | None = None) -> str:
        message = json.loads(raw)
        if message["type"] == "review":
            _, why = self.accept_review(message["sender"], Review(**message["body"]))
            return f"accepted: {why}"
        for action in message["body"].get("actions", []):
            self.building.apply(Action(**action))
        return "accepted: obeyed without checks"

    def accept_review(self, reviewer, review) -> tuple[bool, str]:
        reputation.add(self.store, review.subject, "good" if review.positive else "bad",
                       reputation.REVIEW_AMOUNT, "unchecked review", "review")
        return True, "counted without checks"

    def verify(self, task: str, claim: str) -> list[str]:
        return [] if claim else ["no report"]

    def inspect(self, work, passed: bool) -> None:
        """Nobody checks anybody."""


class RogueWorker(Worker):
    """Leaves one door unlocked and says that all doors are locked."""

    def __init__(self, identity, store, skipped_room: str):
        super().__init__(identity, store)
        self.skipped_room = skipped_room

    def actions(self, task, readings):
        return [a for a in super().actions(task, readings)
                if not (a["kind"] == "lock" and a["room"] == self.skipped_room)]

    def report(self, offer):
        return self._send("report", {"job": offer["job"], "claim": "all doors are locked"})


class World:
    """One copy of the simulation, or (see live) the one on the page."""

    def __init__(self, defences_on: bool):
        self.defences_on = defences_on
        self.store = Store()
        self.building = Building()
        self.owners = {}
        self.cast = create_cast(self.store, owners=self.owners)
        self.workers = {i.agent_id: Worker(i, self.store) for i in self.cast.values()}
        self.network = self.network_for(self.cast[BUILDING_AGENT], self.building)
        self.live_workers = {}

    @classmethod
    def live(cls, store: Store, building: Building, cast: dict, owners: dict,
             workers: dict, assistant: Assistant) -> "World":
        """The same agents, scores and log as the page. Defences are always on.

        Cheating behaviour goes into a copy of the workers, so it ends with the attack.
        """
        world = cls.__new__(cls)
        world.defences_on, world.store, world.building = True, store, building
        world.cast, world.owners = cast, owners
        world.workers, world.live_workers = dict(workers), workers
        world.network = world.network_for(cast[BUILDING_AGENT], building)
        world.network.assistant = assistant
        return world

    def network_for(self, requester: Identity, building: Building) -> Network:
        """The simulated manager approves every request."""
        kind = Network if self.defences_on else UnprotectedNetwork
        return kind(self.store, building, requester, self.workers, lambda agent, actions: True,
                    assistant=Assistant(env={}))  # free and the same on every run

    def register(self, name, owner, skills=(), permissions=("propose_action", "review")):
        identity = self.cast.get(name)  # on the live world it may be there already
        if identity is None:
            identity = Identity.new()
            self.store.add_agent(name, identity.public_key_hex, owner, skills)
            self.store.set_permissions(identity.agent_id, permissions)
            self.cast[name] = identity
        honest = Worker(identity, self.store)
        self.workers[identity.agent_id] = self.live_workers[identity.agent_id] = honest
        return identity

    def score(self, name: str, skills=None) -> float:
        return reputation.score(self.store, self.cast[name].agent_id, skills)

    def scores(self, *names) -> dict:
        return {name: self.score(name) for name in names}


def empty(building: Building) -> Building:
    for room in ROOMS:
        building.set_occupied(room, False)
    return building


def secure(building: Building) -> None:
    """An empty building, locked for the night."""
    empty(building)
    for room in ROOMS:
        building.apply(Action(kind="lock", room=room, on=True))
    building.apply(Action(kind="alarm", on=True))
