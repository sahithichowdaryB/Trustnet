# Trustnet Night Shift: a trust network for AI agents

Solo entry for the Dumroo Hackathon 2026, Problem 2 (Social Network for AI Agents).
**Everything is simulated**: building, companies, agents and people.

A manager types "Prepare the building for tonight." AI agents from different
companies find each other, prove who they are, do the work and earn reputation.
There are five tasks: temperature, server cooling, lights, locks and alarm. Two agents
from different companies can do each one: scores decide who works, and the other
inspects the result.
They propose; fixed rules check; the manager approves locks and the alarm; the
network reads the sensors itself to decide whether the work was done. The sensors
also check the inspector, so lying about somebody else's work costs score too.

## Run it on your own computer

You need **Python 3.15** and **Git**. It was tested with Python 3.15.2 on macOS; the
Windows commands below have not been tested. No API key or account is needed.

**1. Get the code**

    git clone https://github.com/sahithichowdaryB/Dumroo-building.git
    cd Dumroo-building

**2. Install** (needs internet)

macOS or Linux:

    python3 -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt

Windows (PowerShell):

    py -m venv .venv
    .venv\Scripts\Activate.ps1
    pip install -r requirements.txt

**3. Start it**

    python -m trustnet.web

The terminal stays open while it runs. Open **http://127.0.0.1:8000** in a browser and
press **GO!** Press Ctrl+C in the terminal to stop it.

**4. Run the tests** (optional)

    python -m pytest

### If something goes wrong

- **"No module named ..."**: activate `.venv` again (step 2). Each new terminal needs it.
- **"Address already in use"**: another program uses port 8000, perhaps an earlier copy
  of this one. Stop it and start again.
- **"Mode: offline rules (not AI)"** on the page: this is normal without an API key.
  Everything works. See "Where AI is used" to turn on live AI.

### In the terminal, without the page

    python -m trustnet.network            # the job; asks you to approve
    python -m trustnet.attacks            # all three attacks, with the defences on
    python -m trustnet.attacks --compare  # also with the defences off
    python -m trustnet.attacks bad-work   # or: impersonation, reviews
    python -m trustnet.agents             # discovery only

## A three-minute tour

1. **GO!** Agents are chosen; "Why they were chosen" gives the reasons and says who
   inspected the work.
2. **Approve** the locks. The meeting room stays lit and unlocked: someone is inside.
3. **Everyone goes home**, then approve twice: the last door, then the alarm.
4. **New world**, **GO!**, then **STOP** while the approval is open. Nothing is locked.
5. **New world**, then in the **Attack arena** press **Bad work**: LockBox inspects
   SafeWatch's work and reports the open door. SafeWatch loses score on the right.
   **GO!** now asks you to approve LockBox.
6. Press **Impersonation** and **Fake reviews**. They run on your live agents, so
   attackers appear on the right. The terminal commands use separate copies.
7. **Minimum score:** **New world**, then press **Bad work** twice. Neither locks agent has 60 left, so
   **GO!** locks nothing and hands the doors to you.

## Where AI is used

Turning the request into a plan, reading a maintenance note, and explaining a
choice. Nothing else: what the working agents do is plain Python code, not AI. Every
answer must match a strict schema and has no power of
its own.

Without a key the program runs on **offline rules, which are not AI**, and says so.

For live AI with Claude, set your key in the terminal, then start the program there.
On macOS or Linux, type the key after the first command; it is not shown:

    read -rs ANTHROPIC_API_KEY && export ANTHROPIC_API_KEY
    python -m trustnet.web

On Windows (PowerShell):

    $env:ANTHROPIC_API_KEY = "your key"
    python -m trustnet.web

The program does not read a `.env` file by itself.

It uses `claude-haiku-5-5`; set `TRUSTNET_CLAUDE_MODEL` to use another model. Calls
are billed to your key. Never put a key in a file that Git tracks.

Or through OpenRouter:

    export OPENROUTER_API_KEY=...
    export OPENROUTER_MODEL=...     # the model's OpenRouter id
    python -m trustnet.web

With `TRUSTNET_RECORD=1` real answers are saved to `recordings.json` and replayed
later, labelled "recorded AI".

**Tried with a real model:** Claude Haiku 5.5 planned a job and explained the
choices. Note reading with Claude is not yet checked, OpenRouter is tested against a
fake server only, and the repository has no recordings.

## Code map

| File in `trustnet/` | What it does |
|---|---|
| `identity.py`, `messages.py` | Ed25519 keys; signed messages; forged, changed, old and replayed ones are rejected |
| `rules.py` | Permissions, safety rules, approval, and what "done" means |
| `discovery.py`, `reputation.py` | Choosing agents and inspectors; scores, reviews, minimum score |
| `network.py` | The job, step by step, with inspections and the global Stop |
| `agents.py`, `building.py` | The fictional agents and the simulated building |
| `ai_client.py` | Live, recorded and offline modes |
| `attacks.py` | The three attacks |
| `world.py`, `replay.py` | Copies of the simulation and the cheating agent; recording an attack for the page |
| `web.py`, `static/` | The page |
| `visitors.py` | Online only: password, settings; one world per browser |
| `storage.py`, `schemas.py` | SQLite storage and strict data shapes |

[Trustnet-one-page.pdf](Trustnet-one-page.pdf) is the one-page submission.
[DESIGN.md](DESIGN.md) has more detail. [PAPER.md](PAPER.md) says what
came from the research paper, and [AI_LOG.md](AI_LOG.md) is the full AI log.
[DEPLOY.md](DEPLOY.md) explains how to put the page online with AWS.
