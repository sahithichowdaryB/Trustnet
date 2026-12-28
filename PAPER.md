# What came from the research paper

Quanyan Zhu, "Internet of Agentic Things: Networked AI Agents for Closed-Loop IoT
Orchestration", arXiv:2607.12662, 2026. A preprint that proposes a framework.
Section numbers are from its HTML version 1.

## Used, in a simplified form
| In the paper | In this project |
|---|---|
| §5 A user says "Prepare the building for after-hours operation" | The manager's sentence |
| §5.2 Split into subtasks for specialised agents; check occupancy before locks and alarms | Tasks for specialised agents (temperature, cooling, lights, locks, alarm); the safety rules |
| §5.3, §6.7.1 A person in a conference room: keep lights, hold back lock and alarm, tell staff, secure the rest | The meeting-room story |
| §6.7.3 No detected occupancy is not proof a room is empty | Unknown counts as occupied |
| §6.7.3 An unconfirmed lock command is not a successful lock | Only sensors decide "done" |
| §5.3, §6.8 Replan when reality differs | A second agent after a failure; replan if someone arrives |
| §7.1 A malicious instruction hidden in a maintenance note | The note tests in `tests/test_ai.py` |
| §7.2 Least privilege and allow-listed calls | Permissions, deny by default |
| §7.2 Do not trust a message just because it is inside the network | Every message is checked |
| §7.2 Hard safety interlocks, audit logs, human review | Fixed rules, the log, approvals and Stop |
| §8.6 Reversible and irreversible actions need different approval | Lights need none; locks and alarm do |
| §8.2 Capability discovery, named as an open challenge | Our discovery by skill and reputation |

## Not implemented
The cloud, edge and device layers; digital twins; the historian's memory of past
plans; the dynamic-programming model (§6); cameras and energy meters; fallback for
delays; cascading failures; privacy safeguards.

## Added here, not from the paper
Reputation scores, review rules, agents inspecting each other, the minimum score, Ed25519 signed identities and the
attacks with defences off and on. A text search of the paper found no mention of
reputation, minimum scores, signatures or agent identity.

This project does not implement the paper, and the paper reports no experiments
that this could be compared with.
