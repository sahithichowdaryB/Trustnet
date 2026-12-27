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
