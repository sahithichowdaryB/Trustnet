"""A simulated building. No real device or person is involved.

The simulator does what it is told. The fixed rules in rules.py are checked
before anything reaches it.
"""

import copy

# room -> the name of its door
ROOMS = {
    "lobby": "main door",
    "office": "back door",
    "meeting_room": "meeting room door",
    "server_room": "server room door",
}


class Building:
    """The start of the evening: all lit and unlocked, one person still inside."""

    def __init__(self):
        self._rooms = {
            room: {"occupied": False, "celsius": 21.0, "light": True, "locked": False}
            for room in ROOMS
        }
        self._rooms["meeting_room"]["occupied"] = True
        self._rooms["server_room"]["celsius"] = 22.0
        self._alarm_armed = False

    def read_sensors(self) -> dict:
        """A copy of what the sensors report now. 'occupied' is None if unknown."""
        return {"rooms": copy.deepcopy(self._rooms), "alarm_armed": self._alarm_armed}

    def set_occupied(self, room: str, occupied: bool | None) -> None:
        """Simulates people arriving or leaving. None: the sensor does not know."""
        self._rooms[room]["occupied"] = occupied

    def apply(self, action) -> None:
        """Carry out one Action (see schemas.py)."""
        if action.kind == "alarm":
            self._alarm_armed = action.on
        elif action.kind == "temperature":
            self._rooms[action.room]["celsius"] = float(action.celsius)
        elif action.kind == "light":
            self._rooms[action.room]["light"] = action.on
        else:
            self._rooms[action.room]["locked"] = action.on
