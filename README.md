# Trustnet Night Shift: a trust network for AI agents

Solo entry for the Dumroo Hackathon 2026, Problem 2 (Social Network for AI Agents).
**Everything is simulated**: building, companies, agents and people.

A manager types "Prepare the building for tonight." AI agents from different
companies find each other, prove who they are, do the work and earn reputation.
Each has its own task: temperature, server cooling, lights, locks or alarm. Only
locks has two agents, so scores decide who guards the doors.
They propose; fixed rules check; the manager approves locks and the alarm; the
network reads the sensors itself to decide whether the work was done.

## Setup

Tested with Python 3.15.2 on macOS.

    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt
    .venv/bin/python -m pytest

## Run

    .venv/bin/python -m trustnet.web              # then open http://127.0.0.1:8000

In the terminal instead:

    .venv/bin/python -m trustnet.network          # the job; asks you to approve
    .venv/bin/python -m trustnet.attacks          # all attacks, against your defences
    .venv/bin/python -m trustnet.attacks --compare # also with the defences off
    .venv/bin/python -m trustnet.attacks bad-work # or: impersonation, reviews, trust, note, stolen-key
    .venv/bin/python -m trustnet.demos            # vouching, good and bad newcomer
    .venv/bin/python -m trustnet.agents           # discovery only

## A three-minute tour

1. **GO!** Agents are chosen; "Why they were chosen" gives the reasons.
2. **Approve** the locks. The meeting room stays lit and unlocked: someone is inside.
3. **Everyone goes home**, then approve twice: the last door, then the alarm.
4. **New world**, **GO!**, then **STOP** while the approval is open. Nothing is locked.
5. **Attack arena**: press Impersonation, Fake reviews and Bad work. Then Trust
   farming, which partly gets through.
6. **Vouching:** a sponsor shares the risk of the newcomer it recommends.

## Where AI is used

Turning the request into a plan, reading a maintenance note, and explaining a
choice. Nothing else. Every answer must match a strict schema and has no power of
its own.

Without a key the program runs on **offline rules, which are not AI**, and says so.
For live AI through OpenRouter:

    export OPENROUTER_API_KEY=...   # never put a key in a file that Git tracks
    export OPENROUTER_MODEL=...     # the model's OpenRouter id
    .venv/bin/python -m trustnet.web

With `TRUSTNET_RECORD=1` real answers are saved to `recordings.json` and replayed
later, labelled "recorded AI".

**Not yet tried with a real model:** live mode is tested against a fake server only,
and the repository has no recordings.

## Code map

| File in `trustnet/` | What it does |
|---|---|
| `identity.py`, `messages.py` | Ed25519 keys; signed messages; forged, changed, old and replayed ones are rejected |
| `rules.py` | Permissions, safety rules, approval, and what "done" means |
| `discovery.py`, `reputation.py` | Choosing agents; scores, reviews, vouching |
| `network.py` | The job, step by step, with the global Stop |
| `agents.py`, `building.py` | The fictional agents and the simulated building |
| `ai_client.py` | Live, recorded and offline modes |
| `attacks.py`, `demos.py` | The attacks and the vouching demo, on separate copies |
| `web.py`, `static/` | The page |
| `storage.py`, `schemas.py` | SQLite storage and strict data shapes |

[DESIGN.md](DESIGN.md) is the one-page submission. [PAPER.md](PAPER.md) says what
came from the research paper, and [AI_LOG.md](AI_LOG.md) is the full AI log.
