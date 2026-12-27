"""The strict shape of what agents send. Anything else is refused."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Room = Literal["lobby", "office", "meeting_room", "server_room"]


class Strict(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)


class Action(Strict):
    """One change to the building.

    temperature: room and celsius. light: room and on. lock: room and on
    (True = locked). alarm: on only (True = armed).
    """

    kind: Literal["temperature", "light", "lock", "alarm"]
    room: Room | None = None
    celsius: float | None = None
    on: bool | None = None

    @model_validator(mode="after")
    def has_exactly_its_own_fields(self):
        given = {name for name in ("room", "celsius", "on") if getattr(self, name) is not None}
        needed = {"temperature": {"room", "celsius"}, "alarm": {"on"}}.get(self.kind, {"room", "on"})
        if given != needed:
            raise ValueError(f"'{self.kind}' needs exactly: {', '.join(sorted(needed))}")
        return self


class Proposal(Strict):
    """What an agent wants to do, and why."""

    job: str = Field(max_length=40)
    actions: list[Action] = Field(min_length=1, max_length=20)
    reason: str = Field(max_length=300)
