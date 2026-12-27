"""Everything that is saved, in one SQLite database. No private keys, ever."""

import json
import re
import sqlite3
import time
import unicodedata
from dataclasses import dataclass

from trustnet.identity import agent_id

SCHEMA = """
CREATE TABLE IF NOT EXISTS agents (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    name_key TEXT NOT NULL UNIQUE,
    owner TEXT NOT NULL,
    public_key TEXT NOT NULL,
    skills TEXT NOT NULL,
    permissions TEXT NOT NULL DEFAULT '[]',
    trusted INTEGER NOT NULL DEFAULT 0,
    stopped INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS events (
    number INTEGER PRIMARY KEY AUTOINCREMENT,
    agent TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('good', 'bad')),
    amount REAL NOT NULL CHECK (amount >= 0),
    reason TEXT NOT NULL,
    skill TEXT
);
CREATE TABLE IF NOT EXISTS nonces (
    sender TEXT NOT NULL,
    nonce TEXT NOT NULL,
    PRIMARY KEY (sender, nonce)
);
CREATE TABLE IF NOT EXISTS log (
    number INTEGER PRIMARY KEY AUTOINCREMENT,
    time REAL NOT NULL,
    who TEXT NOT NULL,
    what TEXT NOT NULL,
    why TEXT NOT NULL
);
"""


# Only plain English characters, so letters from other alphabets cannot imitate.
ALLOWED_NAME = re.compile(r"[A-Za-z0-9 .,'&-]{1,40}")


def plain(text: str) -> str:
    """Ignore case, spaces and punctuation: 'Safe-Watch ' and 'safewatch' match."""
    folded = unicodedata.normalize("NFKC", text).casefold()
    return "".join(letter for letter in folded if letter.isalnum())


def look_alike_key(name: str) -> str:
    """Names that look the same get the same key: 0 like o, 1 and i like l."""
    key = plain(name).replace("vv", "w").replace("rn", "m")
    return key.translate(str.maketrans("01i", "oll"))


@dataclass(frozen=True)
class Profile:
    id: str
    name: str
    owner: str
    public_key: str
    skills: frozenset
    permissions: frozenset
    trusted: bool
    stopped: bool

    def label(self) -> str:
        """How an agent is always shown: name, owner and short id together."""
        return f"{self.name} ({self.owner}) #{self.id[:8]}"


class Store:
    def __init__(self, path=":memory:"):
        self.db = sqlite3.connect(path)
        self.db.executescript(SCHEMA)

    # --- agents ---

    def add_agent(self, name: str, public_key_hex: str, owner: str = "unknown",
                  skills=()) -> str:
        """Register an agent with no permissions. Raises ValueError if refused.

        The id is computed here, not supplied by the caller. An existing agent
        is never overwritten.
        """
        for text in (name, owner):
            if not ALLOWED_NAME.fullmatch(text) or not plain(text):
                raise ValueError("name and owner need 1 to 40 plain English characters")
        new_id = agent_id(public_key_hex)
        try:
            with self.db:
                self.db.execute(
                    "INSERT INTO agents (id, name, name_key, owner, public_key, skills)"
                    " VALUES (?, ?, ?, ?, ?, ?)",
                    (new_id, name, look_alike_key(name), owner, public_key_hex,
                     json.dumps(sorted(skills))),
                )
        except sqlite3.IntegrityError:
            raise ValueError("this name or key is already registered") from None
        return new_id

    def agents(self) -> list[Profile]:
        rows = self.db.execute(
            "SELECT id, name, owner, public_key, skills, permissions, trusted, stopped"
            " FROM agents ORDER BY id"
        ).fetchall()
        return [
            Profile(row[0], row[1], row[2], row[3], frozenset(json.loads(row[4])),
                    frozenset(json.loads(row[5])), bool(row[6]), bool(row[7]))
            for row in rows
        ]

    def agent(self, some_id: str) -> Profile | None:
        return next((a for a in self.agents() if a.id == some_id), None)

    def public_key_of(self, some_id: str) -> str | None:
        profile = self.agent(some_id)
        return profile.public_key if profile else None

    # --- human operator only: no message from an agent can reach these ---

    def set_permissions(self, some_id: str, permissions) -> None:
        self._update("permissions", json.dumps(sorted(permissions)), some_id)

    def set_owner(self, some_id: str, owner: str) -> None:
        self._update("owner", owner, some_id)

    def set_trusted(self, some_id: str, trusted: bool) -> None:
        self._update("trusted", int(trusted), some_id)

    def set_stopped(self, some_id: str, stopped: bool) -> None:
        self._update("stopped", int(stopped), some_id)

    def _update(self, column: str, value, some_id: str) -> None:
        # column is always one of the fixed names above, never user input.
        with self.db:
            self.db.execute(f"UPDATE agents SET {column} = ? WHERE id = ?", (value, some_id))

    # --- reputation events: only ever added, never edited ---

    def add_event(self, agent: str, kind: str, amount: float, reason: str,
                  skill: str | None = None) -> None:
        """skill: the skill that this piece of verified work used, if any."""
        with self.db:
            self.db.execute(
                "INSERT INTO events (agent, kind, amount, reason, skill)"
                " VALUES (?, ?, ?, ?, ?)",
                (agent, kind, amount, reason, skill),
            )

    def proven_skills(self, agent: str) -> set:
        """Skills used in work that was verified as good."""
        rows = self.db.execute(
            "SELECT skill FROM events WHERE agent = ? AND kind = 'good'"
            " AND skill IS NOT NULL", (agent,)
        )
        return {skill for (skill,) in rows}

    def events(self, agent: str) -> list[tuple[str, float, str]]:
        return self.db.execute(
            "SELECT kind, amount, reason FROM events WHERE agent = ? ORDER BY number",
            (agent,),
        ).fetchall()

    # --- nonces and log ---

    def use_nonce(self, sender: str, nonce: str) -> bool:
        """Remember a nonce. Returns False if this sender already used it."""
        try:
            with self.db:
                self.db.execute("INSERT INTO nonces VALUES (?, ?)", (sender, nonce))
        except sqlite3.IntegrityError:
            return False
        return True

    def add_log(self, who: str, what: str, why: str) -> None:
        with self.db:
            self.db.execute(
                "INSERT INTO log (time, who, what, why) VALUES (?, ?, ?, ?)",
                (time.time(), who, what, why),
            )

    def read_log(self) -> list[tuple[str, str, str]]:
        return self.db.execute("SELECT who, what, why FROM log ORDER BY number").fetchall()

    def close(self) -> None:
        self.db.close()
