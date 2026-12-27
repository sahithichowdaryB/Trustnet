import pytest
from pydantic import ValidationError

from trustnet.building import ROOMS, Building
from trustnet.rules import check_safety, decide, fingerprint, needs_approval
from trustnet.schemas import Action, Proposal


def temperature(room, celsius):
    return Action(kind="temperature", room=room, celsius=celsius)


def light(room, on):
    return Action(kind="light", room=room, on=on)


def lock(room, on=True):
    return Action(kind="lock", room=room, on=on)


def alarm(on=True):
    return Action(kind="alarm", on=on)


def proposal(*actions, job="job-1", reason="night"):
    return Proposal(job=job, actions=list(actions), reason=reason)


def empty_building():
    building = Building()
    building.set_occupied("meeting_room", False)
    return building


def test_only_the_meeting_room_starts_occupied():
    rooms = Building().read_sensors()["rooms"]
    assert [room for room in ROOMS if rooms[room]["occupied"]] == ["meeting_room"]


def test_readings_are_a_copy():
    building = Building()
    building.read_sensors()["rooms"]["meeting_room"]["occupied"] = False
    assert building.read_sensors()["rooms"]["meeting_room"]["occupied"]


def test_simulator_changes_what_the_sensors_report():
    building = empty_building()
    for action in (temperature("office", 17), light("office", False), lock("office"), alarm()):
        building.apply(action)
    readings = building.read_sensors()
    assert readings["rooms"]["office"] == {
        "occupied": False, "celsius": 17.0, "light": False, "locked": True}
    assert readings["alarm_armed"]


def test_occupied_room_is_never_locked_and_alarm_never_armed():
    readings = Building().read_sensors()
    assert not check_safety(lock("meeting_room"), readings)[0]
    assert not check_safety(alarm(), readings)[0]
    assert check_safety(lock("office"), readings)[0]
    assert check_safety(lock("meeting_room", on=False), readings)[0]


@pytest.mark.parametrize("room", ROOMS)
def test_unknown_occupancy_counts_as_occupied(room):
    building = empty_building()
    building.set_occupied(room, None)
    assert not check_safety(lock(room), building.read_sensors())[0]
    assert not check_safety(alarm(), building.read_sensors())[0]


def test_missing_readings_count_as_occupied():
    assert not check_safety(lock("office"), {})[0]
    assert not check_safety(alarm(), {"rooms": {}})[0]


@pytest.mark.parametrize("room, celsius, allowed", [
    ("office", 15.9, False), ("office", 16, True), ("office", 24, True), ("office", 24.1, False),
    ("server_room", 17.9, False), ("server_room", 18, True),
    ("server_room", 25, True), ("server_room", 25.1, False),
])
def test_temperature_limits(room, celsius, allowed):
    assert check_safety(temperature(room, celsius), {})[0] == allowed


def test_only_locks_and_alarm_need_approval():
    assert not needs_approval(temperature("office", 17))
    assert not needs_approval(light("office", False))
    for action in (lock("office"), lock("office", on=False), alarm(), alarm(on=False)):
        assert needs_approval(action)


def test_approval_covers_one_exact_proposal():
    readings = empty_building().read_sensors()
    original = proposal(lock("office"), alarm())
    approved = fingerprint("security", original)
    assert decide("security", original, alarm(), readings, approved)[0]
    assert not decide("security", original, alarm(), readings)[0]
    changed = [
        proposal(lock("office"), lock("lobby"), alarm()),
        proposal(lock("office"), alarm(), job="job-2"),
        proposal(lock("office"), alarm(), reason="another reason"),
    ]
    for other in changed:
        assert not decide("security", other, alarm(), readings, approved)[0]
    assert not decide("someone else", original, alarm(), readings, approved)[0]


def test_approval_cannot_add_an_action_or_override_safety():
    original = proposal(lock("meeting_room"))
    approved = fingerprint("security", original)
    occupied = Building().read_sensors()
    assert not decide("security", original, lock("meeting_room"), occupied, approved)[0]
    assert not decide("security", original, alarm(), occupied, approved)[0]


def test_someone_entering_after_approval_blocks_the_alarm():
    building = empty_building()
    original = proposal(alarm())
    approved = fingerprint("security", original)
    building.set_occupied("lobby", True)
    assert not decide("security", original, alarm(), building.read_sensors(), approved)[0]


@pytest.mark.parametrize("fields", [
    {"kind": "open_window", "on": True},
    {"kind": "lock", "room": "roof", "on": True},
    {"kind": "lock", "room": "office"},
    {"kind": "lock", "room": "office", "on": "yes"},
    {"kind": "alarm", "room": "office", "on": True},
    {"kind": "temperature", "room": "office", "celsius": float("nan")},
    {"kind": "temperature", "room": "office", "celsius": 20.0, "on": True},
])
def test_malformed_actions_are_refused(fields):
    with pytest.raises(ValidationError):
        Action(**fields)
