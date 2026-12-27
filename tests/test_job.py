import pytest

from trustnet.agents import BUILDING_AGENT, Worker, create_cast
from trustnet.building import ROOMS, Building
from trustnet.identity import Identity
from trustnet.messages import create_message
from trustnet.network import Network
from trustnet.reputation import score
from trustnet.discovery import discover
from trustnet.rules import TASKS, unmet

GOAL = "Prepare the building for tonight."


def statuses(result):
    return {t.task: t.status for t in result.tasks}


class Setup:
    def __init__(self, store, approve=lambda agent, actions: True):
        self.store = store
        self.building = Building()
        self.cast = create_cast(store)
        self.workers = {i.agent_id: Worker(i, store) for i in self.cast.values()}
        self.asked = []

        def ask(agent, actions):
            self.asked.append(actions)
            return approve(agent, actions)

        self.network = Network(store, self.building, self.cast[BUILDING_AGENT],
                               self.workers, ask)

    def replace(self, name, worker_class):
        self.workers[self.cast[name].agent_id] = worker_class(self.cast[name], self.store)

    def score(self, name):
        return score(self.store, self.cast[name].agent_id)

    def room(self, name):
        return self.building.read_sensors()["rooms"][name]


@pytest.fixture
def setup(store):
    return Setup(store)


def test_job_works_around_the_person_in_the_meeting_room(setup):
    result = setup.network.run(GOAL)
    assert result.done and result.waiting == ["meeting_room"]
    assert setup.room("meeting_room") == {
        "occupied": True, "celsius": 21.0, "light": True, "locked": False}
    assert not setup.building.read_sensors()["alarm_armed"]
    assert all(setup.room(room)["locked"] for room in ROOMS if room != "meeting_room")


def test_job_is_completed_after_the_person_leaves(setup):
    setup.network.run(GOAL)
    setup.building.set_occupied("meeting_room", False)
    result = setup.network.run(GOAL)
    readings = setup.building.read_sensors()
    assert result.done and not result.waiting
    assert not any(unmet(task, readings) for task in TASKS)
    assert readings["alarm_armed"]


def test_unknown_occupancy_is_treated_as_occupied(setup):
    setup.building.set_occupied("office", None)
    result = setup.network.run(GOAL)
    assert "office" in result.waiting
    assert not setup.room("office")["locked"] and setup.room("office")["light"]


def test_manager_saying_no_changes_nothing_and_blames_nobody(store):
    setup = Setup(store, approve=lambda agent, actions: False)
    before = setup.score("SafeWatch")
    result = setup.network.run(GOAL)
    assert statuses(result) == {
        "climate": "passed", "server_cooling": "passed", "lights": "passed",
        "locks": "rejected by manager", "alarm": "already done"}
    assert not any(setup.room(room)["locked"] for room in ROOMS)
    assert setup.score("SafeWatch") == before


def test_each_task_is_done_by_a_different_agent(setup):
    result = setup.network.run(GOAL)
    done = [t for t in result.tasks if t.agent]
    assert len({t.agent for t in done}) == len(done) == 4  # the alarm stays off tonight


def test_alarm_is_never_armed_over_unlocked_doors(store):
    setup = Setup(store, approve=lambda agent, actions: False)
    for room in ROOMS:
        setup.building.set_occupied(room, False)
    result = setup.network.run(GOAL)
    assert statuses(result)["alarm"] == "handed to manager"
    assert not setup.building.read_sensors()["alarm_armed"]


def test_only_locks_and_the_alarm_are_put_to_the_manager(setup):
    setup.network.run(GOAL)
    assert len(setup.asked) == 1
    assert all("lock" in action or "alarm" in action for action in setup.asked[0])


class Lazy(Worker):
    """Does only part of its job."""

    def actions(self, task, readings):
        return super().actions(task, readings)[:1]


def test_failed_work_goes_to_the_manager(setup):
    setup.replace("Sentinel", Lazy)
    result = setup.network.run(GOAL)
    assert statuses(result)["lights"] == "handed to manager" and not result.done
    assert statuses(result)["locks"] == "passed"  # the other agents still finish


def test_the_second_locks_agent_takes_over_and_is_chosen_next_time(setup):
    setup.replace("SafeWatch", Lazy)
    before = setup.score("SafeWatch")
    result = setup.network.run(GOAL)
    locks = next(t for t in result.tasks if t.task == "locks")
    assert locks.status == "passed" and locks.agent.startswith("LockBox")
    assert setup.score("SafeWatch") < before
    winner = discover(setup.store, setup.cast[BUILDING_AGENT].agent_id, {"locks"}).winner
    assert winner.name == "LockBox"


class LocksEverything(Worker):
    def actions(self, task, readings):
        return [{"kind": "lock", "room": "meeting_room", "on": True}]


def test_unsafe_proposal_is_blocked_and_penalised(setup):
    setup.replace("SafeWatch", LocksEverything)
    before = setup.score("SafeWatch")
    setup.network.run(GOAL)
    assert not setup.room("meeting_room")["locked"]
    assert setup.room("lobby")["locked"]  # LockBox did the job properly
    assert setup.score("SafeWatch") < before


class ClimateOpensDoors(Worker):
    def actions(self, task, readings):
        return [{"kind": "lock", "room": "office", "on": False}]


def test_climate_agent_cannot_touch_locks(setup):
    setup.replace("EcoTemp", ClimateOpensDoors)
    result = setup.network.run(GOAL)
    assert statuses(result)["climate"] == "handed to manager"
    assert any("not part of the climate task" in why for _, _, why in setup.store.read_log())


class CoolsTheWrongRoom(Worker):
    def actions(self, task, readings):
        return [{"kind": "temperature", "room": "server_room", "celsius": 20.0}]


def test_climate_agent_cannot_change_the_server_room(setup):
    setup.replace("EcoTemp", CoolsTheWrongRoom)
    assert statuses(setup.network.run(GOAL))["climate"] == "handed to manager"


def test_stopping_an_agent_during_approval_stops_its_actions(store):
    def stop_then_approve(agent, actions):
        for name in ("SafeWatch", "LockBox"):
            store.set_stopped(setup.cast[name].agent_id, True)
        return True

    setup = Setup(store, approve=stop_then_approve)
    before = setup.score("SafeWatch")
    result = setup.network.run(GOAL)
    assert statuses(result)["locks"] == "handed to manager"
    assert not setup.room("lobby")["locked"]
    assert setup.score("SafeWatch") == before


def test_someone_entering_during_approval_blames_nobody(store):
    def someone_enters(agent, actions):
        setup.building.set_occupied("lobby", True)
        return True

    setup = Setup(store, approve=someone_enters)
    before = setup.score("SafeWatch")
    setup.network.run(GOAL)
    assert not setup.room("lobby")["locked"]
    assert setup.score("SafeWatch") >= before


def test_message_for_another_recipient_is_refused(setup):
    sender = setup.cast["SafeWatch"]
    raw = create_message(sender, Identity.new().agent_id, "report", {})
    assert setup.network.incoming(raw) == "rejected: addressed to someone else"


def test_proposal_outside_a_job_does_nothing(setup):
    raw = create_message(setup.cast["SafeWatch"], "network", "propose_action",
                         {"actions": [{"kind": "lock", "room": "office", "on": True}]})
    assert setup.network.incoming(raw).startswith("refused")
    assert not setup.room("office")["locked"]


def test_request_the_rules_do_not_understand_is_refused(setup):
    with pytest.raises(ValueError):
        setup.network.run("Order pizza")


def test_stop_wins_over_an_approval_given_at_the_same_moment(store):
    def stop_then_approve(agent, actions):
        setup.network.halted.set()
        return True

    setup = Setup(store, approve=stop_then_approve)
    before = setup.score("SafeWatch")
    result = setup.network.run(GOAL)
    assert result.stopped and not result.done
    assert not any(setup.room(room)["locked"] for room in ROOMS)
    assert setup.score("SafeWatch") == before
