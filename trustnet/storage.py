"""Everything that is saved, in one SQLite database. No private keys, ever."""

import functools
import json
import re
import sqlite3
import threading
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
    stopped INTEGER NOT NULL DEFAULT 0,
    needs_credential INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS events (
    number INTEGER PRIMARY KEY AUTOINCREMENT,
    agent TEXT NOT NULL,
    kind TEXT NOT NULL CHECK (kind IN ('good', 'bad')),
    amount REAL NOT NULL CHECK (amount >= 0),
    reason TEXT NOT NULL,
    skill TEXT,
    source TEXT NOT NULL,
    job TEXT
);
CREATE TABLE IF NOT EXISTS jobs (
    number INTEGER PRIMARY KEY AUTOINCREMENT,
    requester TEXT NOT NULL,
    finished INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS participants (
    job TEXT NOT NULL,
    agent TEXT NOT NULL,
    PRIMARY KEY (job, agent)
);
CREATE TABLE IF NOT EXISTS reviews (
    job TEXT NOT NULL,
    reviewer TEXT NOT NULL,
    PRIMARY KEY (job, reviewer)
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


def locked(cls):
    """The job runs in one thread and the web page reads from others."""
    def guard(method):
        @functools.wraps(method)
        def wrapper(self, *args, **kwargs):
            with self._lock:
                return method(self, *args, **kwargs)
        return wrapper

    for name, method in list(vars(cls).items()):
        if callable(method) and not name.startswith("__"):
            setattr(cls, name, guard(method))
    return cls


@locked
class Store:
    def __init__(self, path=":memory:"):
        self._lock = threading.RLock()
        self.db = sqlite3.connect(path, check_same_thread=False)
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

    def needs_credential(self, some_id: str) -> bool:
        row = self.db.execute(
            "SELECT needs_credential FROM agents WHERE id = ?", (some_id,)).fetchone()
        return bool(row and row[0])

    # --- human operator only: no message from an agent can reach these ---

    def require_credential(self, some_id: str) -> None:
        self._update("needs_credential", 1, some_id)

    def replace_key(self, some_id: str, public_key_hex: str) -> None:
        """A new long-term key. The id, and so the reputation, stay."""
        self._update("public_key", public_key_hex, some_id)

    def set_permissions(self, some_id: str, permissions) -> None:
        self._update("permissions", json.dumps(sorted(permissions)), some_id)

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
                  skill: str | None = None, source: str = "history",
                  job: str | None = None) -> None:
        """skill: the skills this piece of verified work used, separated by spaces.

        source: history, work, review, inspection or penalty.
        """
        with self.db:
            self.db.execute(
                "INSERT INTO events (agent, kind, amount, reason, skill, source, job)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (agent, kind, amount, reason, skill, source, job),
            )

    def proven_skills(self, agent: str) -> set:
        """Skills used in work that was verified as good. Inspecting proves nothing."""
        rows = self.db.execute(
            "SELECT skill FROM events WHERE agent = ? AND kind = 'good'"
            " AND skill IS NOT NULL AND source != 'inspection'", (agent,)
        )
        return {name for (skills,) in rows for name in skills.split()}

    def count_events(self, agent: str, source: str, kind: str | None = None) -> int:
        query = "SELECT COUNT(*) FROM events WHERE agent = ? AND source = ?"
        values = [agent, source]
        if kind:
            query += " AND kind = ?"
            values.append(kind)
        return self.db.execute(query, values).fetchone()[0]

    def events(self, agent: str, skills=None) -> list[tuple[str, float, str]]:
        """With skills: success counts only if it used one of them, or was tied to
        no skill. Failures always count."""
        rows = self.db.execute(
            "SELECT kind, amount, reason, skill FROM events WHERE agent = ? ORDER BY number",
            (agent,),
        ).fetchall()
        return [(kind, amount, reason) for kind, amount, reason, used in rows
                if skills is None or kind == "bad" or used is None
                or set(used.split()) & set(skills)]

    def work_skills(self, job: str, agent: str) -> str | None:
        """The skills this agent's verified work on this job used."""
        row = self.db.execute(
            "SELECT skill FROM events WHERE job = ? AND agent = ? AND source = 'work'"
            " AND skill IS NOT NULL", (job, agent)).fetchone()
        return row[0] if row else None

    # --- jobs and reviews ---

    def new_job(self, requester: str) -> str:
        with self.db:
            cursor = self.db.execute("INSERT INTO jobs (requester) VALUES (?)", (requester,))
        job = f"job-{cursor.lastrowid}"
        self.add_participant(job, requester)
        return job

    def add_participant(self, job: str, agent: str) -> None:
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO participants VALUES (?, ?)", (job, agent))

    def finish_job(self, job: str) -> None:
        with self.db:
            self.db.execute("UPDATE jobs SET finished = 1 WHERE 'job-' || number = ?", (job,))

    def job_is_finished(self, job: str) -> bool:
        row = self.db.execute(
            "SELECT finished FROM jobs WHERE 'job-' || number = ?", (job,)).fetchone()
        return bool(row and row[0])

    def customer_is_trusted(self, job: str) -> bool:
        """Did the operator trust the agent that ordered this job?"""
        row = self.db.execute(
            "SELECT trusted FROM jobs JOIN agents ON agents.id = jobs.requester"
            " WHERE 'job-' || number = ?", (job,)).fetchone()
        return bool(row and row[0])

    def took_part(self, job: str, agent: str) -> bool:
        return self.db.execute(
            "SELECT 1 FROM participants WHERE job = ? AND agent = ?",
            (job, agent)).fetchone() is not None

    def use_review(self, job: str, reviewer: str) -> bool:
        """Returns False if this reviewer already reviewed this job."""
        try:
            with self.db:
                self.db.execute("INSERT INTO reviews VALUES (?, ?)", (job, reviewer))
        except sqlite3.IntegrityError:
            return False
        return True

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
