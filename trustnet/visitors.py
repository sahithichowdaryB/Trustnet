"""Who may use the page when it is online, and which world is theirs.

On your own computer none of this asks for anything: the password is only checked
when TRUSTNET_PASSWORD is set, and the server refuses to go online without one.
"""

import base64
import os
import secrets
import threading
from collections import OrderedDict
from dataclasses import dataclass, replace

LOCAL_HOSTS = ("127.0.0.1", "localhost")
MINIMUM_PASSWORD = 12
MAX_WORLDS = 50
ONLINE_AI_LIMIT = 300  # live questions until the server restarts; a job asks about 5


@dataclass(frozen=True)
class Settings:
    host: str = "127.0.0.1"
    port: int = 8000
    allowed_hosts: tuple = LOCAL_HOSTS
    password: str = ""
    ai_limit: int | None = None

    @property
    def online(self) -> bool:
        return bool(self.password)

    @classmethod
    def read(cls, env=None) -> "Settings":
        """Raises ValueError if the page would be open to everyone."""
        env = os.environ if env is None else env
        hosts = tuple(h.strip() for h in env.get("TRUSTNET_ALLOWED_HOSTS", "").split(",")
                      if h.strip())
        found = cls(env.get("TRUSTNET_HOST") or "127.0.0.1", int(env.get("PORT") or 8000),
                    hosts or LOCAL_HOSTS, env.get("TRUSTNET_PASSWORD", ""))
        if found.online:
            found = replace(found, ai_limit=int(env.get("TRUSTNET_AI_LIMIT") or ONLINE_AI_LIMIT))
            if found.ai_limit < 0:
                raise ValueError("TRUSTNET_AI_LIMIT cannot be negative")
        if found.password and len(found.password) < MINIMUM_PASSWORD:
            raise ValueError(f"TRUSTNET_PASSWORD needs at least {MINIMUM_PASSWORD} characters")
        if found.host not in LOCAL_HOSTS and not found.password:
            raise ValueError("set TRUSTNET_PASSWORD before opening the page to other computers")
        return found


def password_is_right(header: str, password: str) -> bool:
    """Checks a browser's login box (HTTP Basic). Any user name will do."""
    kind, _, encoded = header.partition(" ")
    if kind.lower() != "basic":
        return False
    try:
        given = base64.b64decode(encoded, validate=True).partition(b":")[2]
    except ValueError:
        return False
    return secrets.compare_digest(given, password.encode())


class Visitors:
    """Every browser gets its own world. The one unused for longest makes room."""

    def __init__(self, new_world, limit: int = MAX_WORLDS):
        self._new_world = new_world
        self._limit = limit
        self._worlds = OrderedDict()  # secret visitor number -> world, oldest use first
        self._lock = threading.Lock()

    def find(self, visitor: str | None) -> tuple[str, object]:
        """Returns (visitor number, world). An unknown number is never accepted."""
        with self._lock:
            if visitor not in self._worlds:
                visitor = secrets.token_urlsafe(32)
                self._worlds[visitor] = self._new_world()
                if len(self._worlds) > self._limit:
                    _, oldest = self._worlds.popitem(last=False)
                    oldest.stop()  # also ends a job that is waiting for approval
            self._worlds.move_to_end(visitor)
            return visitor, self._worlds[visitor]

    def renew(self, visitor: str) -> None:
        with self._lock:
            self._worlds[visitor] = self._new_world()
