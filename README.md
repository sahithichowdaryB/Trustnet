# Trust network for AI agents

Solo entry for the Dumroo Hackathon 2026, Problem 2. Everything is simulated:
building, companies, agents and people.

Work in progress: Stage 2 of 8. There is a simulated building, fixed safety rules,
agent profiles and discovery. The agents do not do the job yet, and there is no
web page.

## Setup

Tested with Python 3.15.2.

    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt
    .venv/bin/python -m pytest
    .venv/bin/python -m trustnet.agents   # show discovery and the building
