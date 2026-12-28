"""The web page. Run `python -m trustnet.web` and open http://127.0.0.1:8000

It only ever uses the protected Network. Attacks run on the live world, so scores,
attackers and the log stay; the building goes back to the evening start.

Every browser has its own world. DEPLOY.md explains how to run the page online.
"""

import threading
from dataclasses import asdict
from pathlib import Path
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from trustnet.agents import BUILDING_AGENT, Worker, create_cast, replace_keys
from trustnet.ai_client import Assistant
from trustnet.attacks import ATTACKS
from trustnet.building import ROOMS, Building
from trustnet.network import Network
from trustnet.reputation import score
from trustnet.storage import Store
from trustnet.visitors import Settings, Visitors, password_is_right
from trustnet.world import World

STATIC = Path(__file__).parent / "static"
COOKIE = "trustnet_visitor"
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


def create_app(pause: float = PAUSE_SECONDS, assistant: Assistant | None = None,
               settings: Settings = Settings()) -> FastAPI:
    # Online, visitors must not be able to spend money on somebody's AI key.
    assistant = Assistant(env={}) if settings.online else assistant or Assistant()
    visitors = Visitors(lambda: Session(pause, assistant))
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(settings.allowed_hosts))

    @app.middleware("http")
    async def guard(request, call_next):
        if request.url.path == "/health":  # the host's check knows no name or password
            return PlainTextResponse("ok")
        if settings.online and not password_is_right(
                request.headers.get("Authorization", ""), settings.password):
            return PlainTextResponse("password needed", 401, {
                "WWW-Authenticate": 'Basic realm="Trustnet", charset="UTF-8"'})
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = "default-src 'self'"
        response.headers["Cache-Control"] = "no-store"
        return response

    def remember(response: Response, visitor: str) -> None:
        response.set_cookie(COOKIE, visitor, httponly=True, samesite="strict",
                            secure=settings.online)

    def my_world(request: Request, response: Response) -> Session:
        visitor, world = visitors.find(request.cookies.get(COOKIE))
        remember(response, visitor)
        return world

    Mine = Annotated[Session, Depends(my_world)]

    post = {"dependencies": [Depends(from_this_page)]}

    @app.get("/")
    def page(request: Request):
        response = FileResponse(STATIC / "index.html")
        remember(response, visitors.find(request.cookies.get(COOKIE))[0])
        return response

    @app.get("/api/state")
    def state(current: Mine):
        return current.state()

    @app.post("/api/job", **post)
    def job(body: Goal, current: Mine):
        current.start(body.goal)
        return {"ok": True}

    @app.post("/api/approve", **post)
    def approve(body: Answer, current: Mine):
        if not current.decide(body.number, body.approve):
            raise HTTPException(409, "that request is no longer open")
        return {"ok": True}

    @app.post("/api/stop", **post)
    def stop(current: Mine):
        current.stop()
        return {"ok": True}

    @app.post("/api/resume", **post)
    def resume(current: Mine):
        if current.running:
            raise HTTPException(409, "the job is still stopping")
        current.network.halted.clear()
        current.status = "ready"
        current.store.add_log("operator", "released STOP", "steps may run again")
        return {"ok": True}

    @app.post("/api/agent/{agent_id}/stop", **post)
    def stop_agent(agent_id: str, body: Stopped, current: Mine):
        agent = current.store.agent(agent_id)
        if not agent:
            raise HTTPException(404, "no such agent")
        current.store.set_stopped(agent_id, body.stopped)
        current.store.add_log("operator", f"{'stopped' if body.stopped else 'restarted'} "
                                          f"{agent.label()}", "the manager's choice")
        return {"ok": True}

    @app.post("/api/agent/{agent_id}/replace-key", **post)
    def new_key(agent_id: str, current: Mine):
        if agent_id not in current.owners:
            raise HTTPException(404, "this agent has no owner key here")
        replace_keys(current.store, current.owners[agent_id], current.keys[agent_id])
        return {"ok": True}

    @app.post("/api/leave", **post)
    def leave(current: Mine):
        """Simulate everyone leaving, then finish the job."""
        if current.running or current.network.halted.is_set():
            raise HTTPException(409, "wait until the job has paused, and release Stop")
        for room in ROOMS:
            current.building.set_occupied(room, False)
        current.network.caution.clear()
        current.store.add_log("simulation", "everyone has left", "the sensors show empty rooms")
        current.start(current.goal)
        return {"ok": True}

    @app.post("/api/note", **post)
    def note(body: Note, current: Mine):
        if current.running:
            raise HTTPException(409, "wait until the job has paused")
        return current.network.read_note(body.text)

    @app.post("/api/attack/{name}", **post)
    def attack(name: str, current: Mine):
        if name not in ATTACKS:
            raise HTTPException(404, "no such attack")
        title, run = ATTACKS[name]
        return {"title": title, "run": asdict(current.attack(run))}

    @app.post("/api/reset", **post)
    def reset(request: Request, response: Response):
        visitor, old = visitors.find(request.cookies.get(COOKIE))
        old.stop()
        if old.thread:
            old.thread.join(timeout=5)
        visitors.renew(visitor)
        remember(response, visitor)
        return {"ok": True}

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app


def main() -> None:
    import uvicorn

    try:
        settings = Settings.read()
    except ValueError as problem:
        raise SystemExit(f"Not started: {problem}")
    uvicorn.run(create_app(settings=settings), host=settings.host, port=settings.port,
                log_level="warning")


if __name__ == "__main__":
    main()
