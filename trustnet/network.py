"""Runs a job step by step. Run `python -m trustnet.network` to try it.

Agents propose. Fixed rules check, the manager approves, the simulator changes,
and the network reads the sensors itself to decide whether the work passed.
"""

import argparse
import threading
from dataclasses import dataclass, field

from pydantic import ValidationError

from trustnet import reputation
from trustnet.ai_client import Assistant
from trustnet.agents import BUILDING_AGENT, TASK_SKILLS, Worker, create_cast
from trustnet.building import ROOMS, Building
from trustnet.discovery import choose_inspector, discover
from trustnet.identity import Identity
from trustnet.messages import Message, Rejected, create_message
from trustnet.rules import (TASKS, Forbidden, check_safety, decide, fingerprint, in_task,
                            may_be_occupied, needs_approval, receive, unmet)
from trustnet.schemas import Action, Inspection, Proposal, Review
from trustnet.storage import Profile, Store

MAX_ATTEMPTS = 3


class Halted(Exception):
    """The operator pressed Stop."""


@dataclass
class TaskResult:
    task: str
    status: str  # passed, already done, rejected by manager, handed to manager
    agent: str = ""
    attempts: int = 0


@dataclass
class Assignment:
    """One attempt at one task by one agent."""

    job: str
    task: str
    needed: set  # skills
    agent: Profile
    readings: dict  # what the agent was told
    failed: set  # agents that already failed this task


@dataclass
class JobResult:
    job: str
    tasks: list = field(default_factory=list)
    waiting: list = field(default_factory=list)  # rooms that are still in use
    stopped: bool = False

    @property
    def done(self) -> bool:
        return not self.stopped and all(t.status in ("passed", "already done") for t in self.tasks)


def describe(action: Action) -> str:
    if action.kind == "alarm":
        return "arm the alarm" if action.on else "turn the alarm off"
    if action.kind == "temperature":
        return f"set {action.room} to {action.celsius:g} C"
    if action.kind == "light":
        return f"switch the {action.room} light {'on' if action.on else 'off'}"
    return f"{'lock' if action.on else 'unlock'} the {ROOMS[action.room]}"


class Network:
    def __init__(self, store: Store, building: Building, requester: Identity,
                 workers: dict, approve, say=lambda line: None,
                 assistant: Assistant | None = None, pause: float = 0.0):
        """workers: agent id -> Worker. approve(agent label, actions) -> bool.

        Without an assistant the offline rules are used. pause: seconds between steps.
        """
        self.store = store
        self.building = building
        self.requester = requester
        self.workers = workers
        self.approve = approve
        self.say = say
        self.assistant = assistant or Assistant(env={})
        self.pause = pause
        self.halted = threading.Event()  # the global Stop
        self.caution = set()  # rooms a note says are in use
        self.discoveries = {}  # task -> the last ranking and its reasons
        self.verdicts = {}  # job -> reviews that count once the job is finished
        self.focus = None  # (agent id, room) of the latest action, for the page

    def checkpoint(self) -> None:
        """Called before every step. Waits for the pause, then enforces Stop."""
        if self.pause:
            self.halted.wait(self.pause)
        if self.halted.is_set():
            raise Halted

    def readings(self) -> dict:
        """The sensors, made more careful by notes. A note can never free a room."""
        readings = self.building.read_sensors()
        for room in self.caution:
            if readings["rooms"][room]["occupied"] is False:
                readings["rooms"][room]["occupied"] = None
        return readings

    def read_note(self, text: str) -> dict:
        """Read a messy maintenance note. Nothing it asks for is ever carried out."""
        if self.halted.is_set():
            return {"refused": "the system is stopped"}
        reading, source = self.assistant.read_note(text)
        self.note("Building Agent", "read a maintenance note", f"{source}: {reading.summary}")
        if reading.people_in:
            self.caution.update(reading.people_in)
            self.note("network", "be careful",
                      f"treat as in use: {', '.join(reading.people_in)}")
        blocked = []
        for action in reading.requests:
            safe, why = check_safety(action, self.readings())
            if safe:
                why = "a note has no permission and no manager approval"
            self.note("rules", f"blocked: {describe(action)}", why)
            blocked.append(describe(action))
        return {"source": source, "summary": reading.summary,
                "people_in": reading.people_in, "blocked": blocked}

    # --- messages ---

    def deliver(self, raw: str, recipient: str = "network",
                now: float | None = None) -> Message:
        """Check a message. A known sender of a forbidden command is penalised."""
        try:
            return receive(raw, self.store, now, recipient=recipient)
        except Forbidden as error:
            if error.punishable:
                reputation.penalise(self.store, error.sender, str(error))
            raise

    def incoming(self, raw: str, now: float | None = None) -> str:
        """A message that arrives on its own, outside a job. Returns the answer."""
        if self.halted.is_set():
            return "refused: the system is stopped"
        try:
            message = self.deliver(raw, now=now)
            if message.type == "review":
                review = Review.model_validate(message.body)
                accepted, why = self.accept_review(message.sender, review)
            else:
                accepted, why = False, "no open job asked this agent for anything"
        except Rejected as error:
            return f"rejected: {error}"
        except Forbidden as error:
            return f"refused: {error}"
        except ValidationError:
            return "refused: the message body has the wrong format"
        return f"{'accepted' if accepted else 'refused'}: {why}"

    def accept_review(self, reviewer: str, review: Review) -> tuple[bool, str]:
        return reputation.add_review(self.store, reviewer, review.subject, review.job,
                                     review.positive)

    def verify(self, task: str, claim: str) -> list[str]:
        """The agent's claim is ignored: only the sensors count."""
        return unmet(task, self.readings())

    # --- jobs ---

    def run(self, goal: str) -> JobResult:
        plan, source = self.assistant.plan(goal)
        result = JobResult(self.store.new_job(self.requester.agent_id))
        try:
            self.checkpoint()
            self.note("Building Agent", f"{result.job}: {goal[:200]}",
                      f"planned by {source}: {', '.join(plan.tasks)}")
            for task in sorted(plan.tasks, key=TASKS.index):
                if task == "alarm" and self.doors_not_secured(result):
                    self.note("network", "alarm: handed to the manager",
                              "the doors are not confirmed locked")
                    result.tasks.append(TaskResult(task, "handed to manager"))
                    continue
                result.tasks.append(self.run_task(result.job, task))
        except Halted:
            result.stopped = True
            self.note("operator", "STOP", f"{result.job} was stopped before its next step")
            return result
        readings = self.readings()
        result.waiting = [room for room in ROOMS if may_be_occupied(readings, room)]
        if result.waiting:
            self.note("network", "tell the manager",
                      f"occupied or unknown: {', '.join(result.waiting)}. Kept lit, "
                      "comfortable and unlocked, and the alarm stays off")
        self.close_job(result.job)
        return result

    def close_job(self, job: str) -> None:
        """Finish the job. Inspections now count as reviews, under the same review rules."""
        self.store.finish_job(job)
        for inspector, review in self.verdicts.pop(job, {}).items():
            self.accept_review(inspector, review)

    def doors_not_secured(self, result: JobResult) -> bool:
        """The alarm is never armed on top of a failed or refused locking task."""
        readings = self.readings()
        would_arm = not any(may_be_occupied(readings, room) for room in ROOMS)
        return (would_arm and bool(unmet("locks", readings))
                and any(t.task == "locks" for t in result.tasks))

    def run_task(self, job: str, task: str, needed: set | None = None) -> TaskResult:
        needed = needed or TASK_SKILLS[task]
        failed = set()
        for attempt in range(1, MAX_ATTEMPTS + 1):
            self.checkpoint()
            readings = self.readings()
            if not unmet(task, readings):
                self.note("network", f"{task}: nothing to do", "the sensors show it is done")
                return TaskResult(task, "already done", attempts=attempt - 1)

            found = discover(self.store, self.requester.agent_id, needed, failed)
            if not found.winner:
                self.show_discovery(task, found)
                break
            chosen = found.winner
            self.focus = (chosen.id, "lobby")
            self.show_discovery(task, found)
            for candidate in found.ranking:
                self.say(f"  discovery: {candidate.agent.label()}: {candidate.reason}")

            outcome = self.attempt(Assignment(job, task, needed, chosen, readings, failed))
            if outcome == "passed":
                return TaskResult(task, "passed", chosen.label(), attempt)
            if outcome == "rejected":
                return TaskResult(task, "rejected by manager", chosen.label(), attempt)
            if outcome == "failed":
                failed.add(chosen.id)
        self.note("network", f"{task}: handed to the manager", "no agent could finish it")
        return TaskResult(task, "handed to manager", attempts=len(failed))

    def show_discovery(self, task: str, found) -> None:
        """Keep the reasons for the page, with a short explanation."""
        explanation, source = "no agent qualifies", "offline rules"
        if found.winner:
            facts = f"{found.winner.name} for {task}: {found.ranking[0].reason}"
            explanation, source = self.assistant.explain(facts)
        self.discoveries[task] = {
            "explanation": explanation, "source": source,
            "rows": [{"name": c.agent.name, "owner": c.agent.owner, "id": c.agent.id[:8],
                      "reason": c.reason} for c in found.ranking + found.excluded],
        }

    def attempt(self, work: Assignment) -> str:
        """One agent tries once: passed, failed, rejected or changed."""
        try:
            proposal = self.get_proposal(work)
        except (Rejected, Forbidden, ValidationError) as error:
            if self.is_stopped(work.agent):
                return "changed"  # the operator's choice, not the agent's failure
            reason = "wrong format" if isinstance(error, ValidationError) else str(error)
            return self.fail(work, f"no usable proposal ({reason})")

        problem = self.rule_broken(work, proposal)
        if problem:
            return self.fail(work, f"forbidden proposal ({problem})")

        approved = None
        sensitive = [action for action in proposal.actions if needs_approval(action)]
        if sensitive:
            if not self.manager_approves(work.agent, sensitive):
                return "rejected"
            approved = fingerprint(work.agent.id, proposal)
            self.note("manager", "approved this exact proposal", approved[:12])

        self.carry_out(work.agent, proposal, approved)
        if self.is_stopped(work.agent):
            return "changed"  # no reputation either way; another agent takes over
        return self.judge(work)

    def is_stopped(self, agent: Profile) -> bool:
        return self.store.agent(agent.id).stopped

    def get_proposal(self, work: Assignment) -> Proposal:
        """Signed job offer, signed acceptance, signed proposal."""
        worker = self.workers.get(work.agent.id)
        if worker is None:
            raise Rejected("the agent did not answer")
        self.checkpoint()
        offer = create_message(self.requester, work.agent.id, "job_offer",
                               {"job": work.job, "task": work.task, "readings": work.readings})
        reply, offered = worker.accept(offer)
        self.expect(reply, work.agent.id, "accept_job")
        self.note(work.agent.label(), f"accepted the {work.task} task", work.job)
        self.checkpoint()
        message = self.expect(worker.propose(offered), work.agent.id, "propose_action")
        proposal = Proposal.model_validate(message.body)
        if proposal.job != work.job:
            raise Rejected("the proposal is for another job")
        self.note(work.agent.label(),
                  "proposed: " + ", ".join(map(describe, proposal.actions)), proposal.reason)
        return proposal

    def rule_broken(self, work: Assignment, proposal: Proposal) -> str | None:
        """Judged on what the agent was told, so it is blamed only for its own choice."""
        for action in proposal.actions:
            safe, why = check_safety(action, work.readings)
            if not in_task(work.task, action):
                safe, why = False, f"not part of the {work.task} task"
            if not safe:
                self.note("rules", f"blocked: {describe(action)}", why)
                return why
        return None

    def manager_approves(self, agent: Profile, sensitive: list) -> bool:
        self.checkpoint()
        if self.approve(agent.label(), [describe(action) for action in sensitive]):
            return True
        self.checkpoint()  # a Stop also ends a waiting approval
        self.note("manager", "rejected the proposal", "nothing was changed")
        return False

    def carry_out(self, agent: Profile, proposal: Proposal, approved: str | None) -> None:
        """Every action is checked again, against the sensors as they are now."""
        for action in proposal.actions:
            self.checkpoint()
            if self.is_stopped(agent):
                self.note("operator", "stopped the agent", "its remaining actions are dropped")
                return
            allowed, why = decide(agent.id, proposal, action, self.readings(), approved)
            self.note("rules", f"{'allowed' if allowed else 'blocked'}: {describe(action)}", why)
            if allowed:
                self.focus = (agent.id, action.room or "lobby")
                self.building.apply(action)

    def judge(self, work: Assignment) -> str:
        """The agent reports, the sensors decide, and another agent inspects."""
        agent, task = work.agent, work.task
        self.checkpoint()
        try:
            report = self.workers[agent.id].report({"job": work.job, "task": task})
            claim = self.expect(report, agent.id, "report").body.get("claim")
        except (Rejected, Forbidden):
            claim = None
        self.note(agent.label(), "reported", str(claim)[:200])
        problems = self.verify(task, claim)

        self.checkpoint()
        now = self.readings()
        if problems and any(now["rooms"][r]["occupied"] != work.readings["rooms"][r]["occupied"]
                            for r in ROOMS):
            self.note("network", "plan again", "someone arrived or left during the task")
            return "changed"
        if problems:
            self.fail(work, "sensors say " + "; ".join(problems))
        else:
            self.store.add_participant(work.job, agent.id)
            reputation.record_work(self.store, agent.id, True, f"{task}: confirmed by sensors",
                                   work.needed & agent.skills, work.job)
            self.say(f"  PASSED: {task}, confirmed by the sensors")
        self.inspect(work, passed=not problems)
        return "failed" if problems else "passed"

    def inspect(self, work: Assignment, passed: bool) -> None:
        """An agent from another owner checks the work, and is itself checked.

        The sensors keep the last word: a wrong inspection costs the inspector points
        and says nothing about the worker.
        """
        inspector = choose_inspector(self.store, work.agent, self.requester.agent_id,
                                     work.needed, work.failed)
        if inspector is None or inspector.id not in self.workers:
            self.note("network", f"{work.task}: no inspection", "no independent agent is left")
            return
        self.checkpoint()
        self.focus = (inspector.id, self.focus[1] if self.focus else "lobby")
        readings = self.readings()
        request = create_message(self.requester, inspector.id, "inspection_request", {
            "job": work.job, "task": work.task, "worker": work.agent.id, "readings": readings})
        try:
            answer = self.expect(self.workers[inspector.id].inspect(request),
                                 inspector.id, "inspection")
            found = Inspection.model_validate(answer.body)
            if (found.job, found.task) != (work.job, work.task):
                raise Rejected("the inspection is for other work")
        except (Rejected, Forbidden, ValidationError):
            self.note("network", f"{work.task}: no inspection",
                      f"no usable answer from {inspector.name}")
            return
        self.note(inspector.label(), f"inspected {work.agent.name}'s {work.task} work",
                  f"{'good' if found.passed else 'bad'}: {found.reason}")
        self.store.add_participant(work.job, inspector.id)
        truth = not unmet(work.task, readings)
        correct = found.passed == truth
        reputation.record_inspection(
            self.store, inspector.id, correct,
            f"{work.task} inspection {'agrees with' if correct else 'contradicts'} the sensors",
            work.needed, work.job)
        if correct and truth == passed:
            # One review per inspector and job, so the first one is kept.
            self.verdicts.setdefault(work.job, {}).setdefault(inspector.id, Review(
                job=work.job, subject=work.agent.id, positive=passed))
        shown = f"{inspector.name}: {'good work' if found.passed else 'bad work'}" + (
            "" if correct else " (wrong, the sensors disagree)")
        if work.task in self.discoveries:
            self.discoveries[work.task] = {**self.discoveries[work.task], "inspection": shown}

    def expect(self, raw: str, sender: str, type: str) -> Message:
        message = self.deliver(raw)
        if (message.sender, message.type) != (sender, type):
            raise Rejected(f"expected '{type}' from the chosen agent")
        return message

    def fail(self, work: Assignment, reason: str) -> str:
        reason = f"{work.task}: {reason}"
        self.store.add_participant(work.job, work.agent.id)
        reputation.record_work(self.store, work.agent.id, False, reason[:300], job=work.job)
        self.say(f"  FAILED: {reason}")
        return "failed"

    def note(self, who: str, what: str, why: str) -> None:
        self.store.add_log(who, what, why)
        self.say(f"{who}: {what} ({why})")


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare the simulated building.")
    parser.add_argument("goal", nargs="?", default="Prepare the building for tonight.")
    parser.add_argument("--yes", action="store_true", help="approve everything automatically")
    args = parser.parse_args()

    def approve(agent: str, actions: list) -> bool:
        print(f"\nApproval needed for {agent}:\n  - " + "\n  - ".join(actions))
        return args.yes or input("Approve? [y/N] ").strip().lower() == "y"

    store, building = Store(), Building()
    cast = create_cast(store)
    workers = {identity.agent_id: Worker(identity, store) for identity in cast.values()}
    assistant = Assistant()
    network = Network(store, building, cast[BUILDING_AGENT], workers, approve, say=print,
                      assistant=assistant)

    print(f"Mode: {assistant.mode}. Everything is simulated.\n")
    try:
        result = network.run(args.goal)
    except ValueError:
        parser.error("the request was not understood")
    if result.waiting and result.done:
        input("\nPress Enter when the person has left... ") if not args.yes else None
        for room in result.waiting:
            building.set_occupied(room, False)
        print(f"Simulation: {', '.join(result.waiting)} is now empty.\n")
        result = network.run(args.goal)

    print("\nSensors now:")
    readings = building.read_sensors()
    for room, state in readings["rooms"].items():
        print(f"  {room}: {state}")
    print(f"  alarm armed: {readings['alarm_armed']}")
    print(f"Result: {'done' if result.done and not result.waiting else 'not complete'}")


if __name__ == "__main__":
    main()
