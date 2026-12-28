# AI log

Tool: Claude Code (model: Claude Sonnet 5.6).

## Earlier project: a freezer version (27 Dec)

My first attempt used a shop freezer as the task. The entries in this section are
carried over from its log. I then changed the task to running a building.

### Planning

Used for: explaining the brief back, proposing the file list and default rules.

Mistakes in the AI's proposal, caught by me:
- Reviews: it proposed a flat 0.25 per accepted review, so a new account would
  still have changed a score. I changed it to 0.25 x reviewer weight.
- Vouching: its +0.5 gave a vouched newcomer a score of 60, above an honest
  technician at 50. I added a demo starting history for trusted technicians,
  and limits on who may vouch and when the sponsor is penalised.

My other decisions:
- A forbidden command signed by a known agent adds 2 to its bad score. A forged
  signature penalises nobody.
- Use a virtual environment; leave Python 3.15 at once if a library fails.
- Use OpenRouter, with key and model name from environment variables.

### Stage 1

Used for: writing identity.py, messages.py, storage.py and their tests.

### Stage 2

Used for: profiles, permissions, discovery, name checks and their tests.

My additions to the plan: look-alike names are rejected, permissions are deny by
default and only the operator changes profiles, stopped and same-owner agents are
never chosen.

AI mistake, found by the AI while building this stage: Stage 1 registered agents
with INSERT OR REPLACE. With profiles added, registering the same key again would
have overwritten an agent's profile. Changed to refuse duplicates, with a test.

### My practice change: reject a message to yourself

I chose where the rule goes in open_message (after the signature check, before
the nonce is saved) and wrote the test, both with AI guidance. Until the
signature is verified, the sender is only a claim.

My test failed with "DID NOT RAISE Rejected". The AI found and fixed the cause:
the test helper command(), which the AI had written, always sent to "freezer" and
silently put my recipient= into the message body. The fix gives the helper a
recipient argument. My rule and my test are unchanged.

### Stage 3

Used for: freezer simulator, offline keyword rules, message schemas, Safety agent,
the job flow and their tests. None of this code was reused.

## Building version, Stage 1: reuse (27 Dec)

Used for: copying the parts that still fit into a new folder. The old folder was
not changed.

- Unchanged: identity.py, messages.py (with my self-message rule), storage.py,
  reputation.py, test_identity.py, test_storage.py, requirements.txt.
- rules.py: kept the permission check, removed the freezer temperature limits,
  new message types.
- discovery.py: kept the ranking, renamed the permission to propose_action.
- test_messages.py, test_rules.py, conftest.py: freezer words replaced.
- test_discovery.py: rewritten, because it used the freezer agents.
- Not copied: freezer.py, agents.py, network.py, ai_client.py, schemas.py and
  their tests.

## Building version, Stage 2: simulator, rules, profiles, discovery (27 Dec)

Used for: building.py, schemas.py, the safety rules, the cast, proven and claimed
skills, stricter name checks and their tests.

My decision: I dropped the practice change per stage that I had first asked for.

AI mistake, found by running the tests: it tightened the allowed characters in
names but left an old test name containing "!", so one test failed. The test name
was changed; the rule was kept.

## Building version, Stages 3 to 5: job, reputation, attacks (27 Dec)

I asked the AI to build all three stages without stopping ("run to 5"). I did not
review them stage by stage.

Used for: the offline job flow, reviews, vouching, the attacks and their tests.

Choices the AI made, for me to check:
- A third security agent (Watchman), so that three attempts are possible. One old
  test now expects three security candidates instead of two.
- The night temperature targets and the other assumptions added to DESIGN.md.
- The trust attack uses made-up skills ("blinds", "curtains") to win easy jobs.

AI mistake, found by the AI while reviewing its own code: stopping an agent during
a task would have counted as that agent's failed work. Fixed, with a test.

Result to report honestly: the trust attack partly gets through (see DESIGN.md).

## Building version, Stages 6 to 8: web page, AI modes, documents (27 Dec)

I asked the AI to build all three stages without stopping ("run to 8"), with a
visually appealing Roblox-like look and graphics. I did not review them stage by
stage.

Used for: the Stop button, web server, page and drawings, the AI client, the
maintenance-note test, README, DESIGN.md and tests.

Choices the AI made, for me to check:
- An original blocky toy style with its own robot characters. It does not use
  Roblox's name, logo or characters.
- A note can only add caution about a room; nothing it asks for is carried out.
- A fifth attack button for the poisoned note, using a hand-written reply that
  obeys it, labelled as not AI.

Not done: no model was chosen and live AI was never called, because no key was
set. There are no recorded answers.

The paper: a helper agent read the abstract and the first part of the HTML
version; the rest only as a summary. I still need to read it myself.

## After checking against the official problem statement (27 Dec)

The AI compared the project with the hackathon PDF and found gaps in its own
work: permissions were not shown on the page, vouching was not visible, and the
one-page document lacked required parts. Fixed: permissions on agent cards, a
vouching demo, a rewritten DESIGN.md and a new PAPER.md.

The AI then read the paper's HTML version itself (building example, safety and
research sections) to write PAPER.md. I still need to read it myself.

After trying the page, I noticed that pressing an attack showed only text. I asked
for an animation; the AI added one for impersonation and bad work, replaying
states recorded during the real run.

I then asked for the same for the other attacks; the AI animated fake reviews,
trust farming, the poisoned note and vouching the same way.

I asked for the attacks on the page to run only with defences on, and to show
what the impersonation does. The AI removed the defences-off side from the page
and added the fake message and the checks. The terminal still has --compare.

After reading a vendor article on agent impersonation, I asked for short-lived
credentials and key replacement. The AI added them, with a "Stolen key" attack
that shows a stolen key still works for up to 5 minutes.

I asked for the impersonation scene to show the attacker posing as SafeWatch.
The AI added a disguise, the command flying to the network and a 1-to-4 tracker.

I asked for each agent to do a different task, with no backups. The AI made five
tasks, one agent each. It warned that a failed task now waits for the manager (in
the bad-work attack the door stays open) and that discovery looks weaker. The new
tests also showed a mistake in its change: a refused lock reported the alarm as
handed to the manager even with someone inside. The AI fixed it.

I then asked whether backups would score better. The AI recommended a second agent
for the locks only, so that reputation can change who is chosen. I agreed, and it
added LockBox.

I asked for a score per skill, and for the page's attacks to run on the live world.
The AI built both. While doing it, it found that easy jobs were recorded as locks
work, and that a customer who adds "locks" to an easy job still gets through.

I asked for the attack animations to play on the main building map instead of in a
separate scene. The AI moved them there and removed the separate scene.

I asked to remove every attack except impersonation, fake reviews and bad work.
The AI removed trust farming, the poisoned note and the stolen key, and kept the
two weaknesses they had shown written in DESIGN.md.

I asked for other features, then had the AI remove vouching and add a minimum score
for risky work (locks and alarm). The AI suggested the idea. It pointed out that an
agent below the minimum has no way to earn its way back.

I asked to use a Claude key. The AI added direct Claude support with Anthropic's
SDK, tested against a fake server only, and stopped tests from reading real keys.

I added my Claude key. Claude Haiku 5.5 planned a job and explained the choices in
the running app. I also asked for a tidier layout; the AI moved "Why they were
chosen" under the attack arena.

## Agent inspection and trusted customers (28 Dec)

I asked the AI (now Claude Opus 5.6) to score the project strictly against the judging
table. Its main criticisms: four of the five tasks had only one possible agent, honest
reviews never happened, and a fake customer could build up a score. I asked how to do
better, it proposed four changes, and I asked for all of them:
- a second agent for every task, by giving existing agents a second skill
- agents that inspect each other's work (the AI's idea)
- only jobs from trusted customers count
- a tidier structure: attacks.py split into three files, and the long attempt function
  in network.py split into steps

The AI saw while designing it that inspections could have let a newcomer "prove" the
locks skill without ever locking a door. Inspections therefore never prove a skill,
with a test. Nine old tests expected the earlier rules and were changed to match.
