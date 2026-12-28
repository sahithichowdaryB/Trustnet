# Trustnet Night Shift: design

**Idea:** an agent is believed only as far as it has proven itself, and never about
whether its own work is done. Everything is simulated.

## Design
A Building agent coordinates six agents from six owners. Each of the five tasks (room
temperature, server cooling, lights, locks, alarm) has two agents that can do it. Plan → discovery (proven skill 1, claimed 0.5, then score)
→ signed job offer → signed proposal → fixed rules → manager approves locks and
alarm → simulator → sensors → inspection by another agent → reputation. Permissions are deny by default. The
manager can stop one agent, or everything before the next step.

**Score** = 100 × good / (good + bad), from stored events, starting at 1 and 1.
Discovery uses the score for the skill needed: success at other work is left out,
failures always count.

## Why it is hard to cheat
- Messages are signed (Ed25519); changed, old and replayed ones are rejected.
- A running agent holds only a 5-minute key, signed by its owner's long-term key.
  The manager can replace keys; the agent keeps its id and reputation.
- Success comes from sensors, never from the agent's report.
- Reviews need a finished job both took part in, a different owner, one per job,
  and weigh 0.25 × reviewer weight. New accounts weigh 0.
- Failure costs 2, success earns 1.
- Only jobs from customers the operator trusts change scores. An invented customer can
  neither raise a friend nor ruin a rival.

## Attack results (defences on)
| Attack | What the bad agent tried | Response | Its score |
|---|---|---|---|
| Impersonation | Forged, changed and replayed messages; a command under its own name | All rejected | 50 → 25 (own name only: a forger is unknown) |
| Fake reviews | 10 accounts praise it, some with made-up owners | All refused | 50 → 50 |
| Bad work | Leaves a door open, reports "all locked" | Sensors disagree and LockBox's inspection confirms it; LockBox locks the door and is first choice next time | 70 → 57.1 (failed work 58.3, then a bad review) |

**Known weaknesses:** a customer the operator trusts by mistake can still build up its
own agent's score. Inspectors see the same sensors as the network, so a broken sensor
fools both. A stolen running key works for up to 5 minutes.

## Agents inspect each other
After each task, an agent from another owner with the same skill proven checks the
result and signs a verdict. The sensors keep the last word:
- Correct verdict: +0.25 for the inspector, and it counts as a review of the worker
  under the normal review rules.
- Wrong verdict: 2 bad for the inspector, and no effect on the worker.

Inspecting does not prove a skill, so a newcomer cannot inspect its way to the doors.
An agent that failed a task does not inspect its replacement. If no independent agent
is left, the log says so and the sensors decide alone.
Where the idea came from: Claude Code suggested it when I asked how to improve the
project, and I chose to build it.

## My feature: a minimum score for risky work
Doors and alarm go only to an agent with that skill proven and a score of 60 for
it. If nobody qualifies, the job goes to the manager instead of the next best
agent. A newcomer cannot touch them. An agent below 60 gets no risky work, but it can
inspect: in our test SafeWatch qualifies again after four honest inspections. If both
locks agents are below 60 there is nothing to inspect, and the manager keeps the doors.
Where the idea came from: Claude Code suggested it when I asked for other
features, and I chose it in place of vouching.

## Left out, and why
- More than two agents per task: if both fail, the manager takes over.
- AI only plans the request, explains choices and reads notes. It was run live with
  Claude Haiku 5.5; OpenRouter only against a fake server. Without a key, offline
  rules are used, which are not AI. The agents' actions are plain code by design.
- Separate processes, saved state, a login: not needed to show the trust rules.
  All agents and owner keys share one program, so someone reading its memory could
  take long-term keys too.

## AI log (full version in AI_LOG.md)
**Used for:** Claude Code, for planning, code, tests, the page and documents, from my
brief. I did not review the later stages one by one.
**What it got wrong:** a flat review amount let new accounts change scores; a
vouched newcomer (a feature since removed) outranked an honest agent; re-registering could overwrite a
profile; a test helper ignored the recipient; a stopped agent would have been
penalised; its first version of this page missed required parts.
**What I changed or rejected:** review weight, replacing vouching with a minimum score, demo starting
histories, rejecting self-addressed messages, and dropping a freezer task for a
building.

Inspired by Q. Zhu, "Internet of Agentic Things", arXiv:2607.12662 (see PAPER.md).
