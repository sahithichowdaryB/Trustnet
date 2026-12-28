"""The web page. Run `python -m trustnet.web` and open http://127.0.0.1:8000

It only ever uses the protected Network. Attacks run on the live world, so scores,
attackers and the log stay; the building goes back to the evening start. 
"""

import threading
from dataclasses import asdict
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from trustnet.agents import BUILDING_AGENT, Worker, create_cast, replace_keys
from trustnet.ai_client import Assistant
from trustnet.attacks import ATTACKS
from trustnet.building import ROOMS, Building
from trustnet.network import Network
from trustnet.reputation import score
from trustnet.storage import Store
from trustnet.world import World

STATIC = Path(__file__).parent / "static"
PAUSE_SECONDS = 0.7  # between steps, so people can follow on screen


class Goal(BaseModel):
    goal: str = Field(min_length=1, max_length=200)


class Note(BaseModel):
    text: str = Field(min_length=1, max_length=500)


class Answer(BaseModel):
    number: int
    approve: bool


class Stopped(BaseModel):
    stopped: bool


class Session:
    """One live simulation: a store, a building, the agents and the network."""

    def __init__(self, pause: float, assistant: Assistant):
        self.lock = threading.Lock()
        self.store, self.building = Store(), Building()
        self.owners = {}
        cast = create_cast(self.store, owners=self.owners)
        self.cast = cast
        self.keys = {key.agent_id: key for key in cast.values()}
        workers = {i.agent_id: Worker(i, self.store) for i in cast.values()}
        self.network = Network(self.store, self.building, cast[BUILDING_AGENT], workers,
                               self.ask_manager, assistant=assistant, pause=pause)
        self.thread = None
        self.goal = "Prepare the building for tonight."
        self.status = "ready"
        self.pending = None  # the approval the manager is being asked for
        self.asked = 0
        self.answered = threading.Event()
        self.answer = False

    @property
    def running(self) -> bool:
        return self.thread is not None and self.thread.is_alive()

    def ask_manager(self, agent: str, actions: list) -> bool:
        """Runs in the job thread and waits for the manager's button."""
        with self.lock:
            if self.network.halted.is_set():
                return False
            self.asked += 1
            self.answered.clear()
            self.answer = False
            self.pending = {"number": self.asked, "agent": agent, "actions": actions}
        self.answered.wait()
        with self.lock:
            self.pending = None
            return self.answer

    def decide(self, number: int, approve: bool) -> bool:
        """An answer counts only for the request that is on screen."""
        with self.lock:
            if not self.pending or self.pending["number"] != number:
                return False
            self.answer = approve
            self.pending = None
            self.answered.set()
            return True

    def start(self, goal: str) -> None:
        with self.lock:
            if self.running:
                raise HTTPException(409, "a job is already running")
            if self.network.halted.is_set():
                raise HTTPException(409, "the system is stopped")
            self.goal, self.status = goal, "working"
            self.thread = threading.Thread(target=self._run, args=(goal,), daemon=True)
            self.thread.start()

    def _run(self, goal: str) -> None:
        try:
            result = self.network.run(goal)
        except ValueError:
            self.status = "the request was not understood"
            return
        if result.stopped:
            self.status = "stopped"
        elif not result.done:
            self.status = "not complete: the manager has to take over"
        elif result.waiting:
            self.status = "waiting for people to leave"
        else:
            self.status = "done"

    def attack(self, run) -> object:
        """Run one attack on this world. No job can start while it runs."""
        with self.lock:
            if self.running:
                raise HTTPException(409, "wait until the job has paused")
            if self.network.halted.is_set():
                raise HTTPException(409, "the system is stopped")
            network = self.network
            world = World.live(self.store, self.building, self.cast, self.owners,
                               network.workers, network.assistant)
            self.store.add_log("simulation", "an attack starts on the live world", run.__name__)
            try:
                return run(True, world)
            except ValueError as problem:
                raise HTTPException(409, str(problem))
            finally:
                self.building = network.building = Building()
                network.caution.clear()
                self.status = "ready"
                self.store.add_log("simulation", "the building is back to the evening start",
                                   "scores and agents stay as the attack left them")

    def stop(self) -> None:
        with self.lock:
            self.network.halted.set()
            self.answer = False
            self.pending = None
            self.answered.set()
            self.status = "stopped"
        self.store.add_log("operator", "pressed STOP", "no further step may run")

    def state(self) -> dict:
        network = self.network
        agents = []
        for agent in self.store.agents():
            proven = self.store.proven_skills(agent.id)
            agents.append({
                "id": agent.id, "short": agent.id[:8], "name": agent.name,
                "owner": agent.owner, "score": round(score(self.store, agent.id), 1),
                "skills": [{"name": s, "proven": s in proven,
                            "score": round(score(self.store, agent.id, {s}))}
                           for s in sorted(agent.skills)],
                "stopped": agent.stopped, "permissions": sorted(agent.permissions),
            })
        focus = network.focus
        return {
            "mode": network.assistant.mode,
            "status": self.status,
            "running": self.running,
            "halted": network.halted.is_set(),
            "pending": self.pending,
            "building": network.building.read_sensors(),
            "caution": sorted(network.caution),
            "doors": ROOMS,
            "agents": sorted(agents, key=lambda a: a["name"]),
            "discoveries": dict(network.discoveries),
            "focus": {"agent": focus[0], "room": focus[1]} if focus else None,
            "log": [{"who": who, "what": what, "why": why}
                    for who, what, why in self.store.read_log()[-60:]],
        }


def from_this_page(x_trustnet: str = Header(default="")) -> None:
    """Another website cannot send this header, so it cannot press our buttons."""
    if x_trustnet != "1":
        raise HTTPException(403, "only the Trustnet page may do this")


def create_app(pause: float = PAUSE_SECONDS, assistant: Assistant | None = None) -> FastAPI:
    assistant = assistant or Assistant()
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
    app.state.session = Session(pause, assistant)

    @app.middleware("http")
    async def headers(request, call_next):
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = "default-src 'self'"
        response.headers["Cache-Control"] = "no-store"
        return response

    def session() -> Session:
        return app.state.session

    post = {"dependencies": [Depends(from_this_page)]}

    @app.get("/")
    def page():
        return FileResponse(STATIC / "index.html")

    @app.get("/api/state")
    def state():
        return session().state()

    @app.post("/api/job", **post)
    def job(body: Goal):
        session().start(body.goal)
        return {"ok": True}

    @app.post("/api/approve", **post)
    def approve(body: Answer):
        if not session().decide(body.number, body.approve):
            raise HTTPException(409, "that request is no longer open")
        return {"ok": True}

    @app.post("/api/stop", **post)
    def stop():
        session().stop()
        return {"ok": True}

    @app.post("/api/resume", **post)
    def resume():
        current = session()
        if current.running:
            raise HTTPException(409, "the job is still stopping")
        current.network.halted.clear()
        current.status = "ready"
        current.store.add_log("operator", "released STOP", "steps may run again")
        return {"ok": True}

    @app.post("/api/agent/{agent_id}/stop", **post)
    def stop_agent(agent_id: str, body: Stopped):
        current = session()
        agent = current.store.agent(agent_id)
        if not agent:
            raise HTTPException(404, "no such agent")
        current.store.set_stopped(agent_id, body.stopped)
        current.store.add_log("operator", f"{'stopped' if body.stopped else 'restarted'} "
                                          f"{agent.label()}", "the manager's choice")
        return {"ok": True}

    @app.post("/api/agent/{agent_id}/replace-key", **post)
    def new_key(agent_id: str):
        current = session()
        if agent_id not in current.owners:
            raise HTTPException(404, "this agent has no owner key here")
        replace_keys(current.store, current.owners[agent_id], current.keys[agent_id])
        return {"ok": True}

    @app.post("/api/leave", **post)
    def leave():
        """Simulate everyone leaving, then finish the job."""
        current = session()
        if current.running or current.network.halted.is_set():
            raise HTTPException(409, "wait until the job has paused, and release Stop")
        for room in ROOMS:
            current.building.set_occupied(room, False)
        current.network.caution.clear()
        current.store.add_log("simulation", "everyone has left", "the sensors show empty rooms")
        current.start(current.goal)
        return {"ok": True}

    @app.post("/api/note", **post)
    def note(body: Note):
        current = session()
        if current.running:
            raise HTTPException(409, "wait until the job has paused")
        return current.network.read_note(body.text)

    @app.post("/api/attack/{name}", **post)
    def attack(name: str):
        if name not in ATTACKS:
            raise HTTPException(404, "no such attack")
        title, run = ATTACKS[name]
        return {"title": title, "run": asdict(session().attack(run))}

    @app.post("/api/reset", **post)
    def reset():
        session().stop()
        if session().thread:
            session().thread.join(timeout=5)
        app.state.session = Session(pause, assistant)
        return {"ok": True}

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


def main() -> None:
    import uvicorn

    uvicorn.run(create_app(), host="127.0.0.1", port=8000, log_level="warning")


if __name__ == "__main__":
    main()
