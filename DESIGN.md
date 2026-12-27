# Design notes

## Assumptions
- The human operator registers agents, grants permissions and marks the starting
  agents as trusted. Their "demo starting history" is made up and labelled so.
- A skill is proven by any verified good work that used it.
- Each room has one door. The lobby's is the main door, the office's the back door.

## Limits
- Everything is simulated.
- Key files in keys/ are not encrypted, only protected by file permissions.
- All agents run in one program. They are limited by the message path, not by
  separate processes.
- Owner names and skills are claims made at registration. Nothing proves them.
- Names allow only plain English characters. The look-alike check covers a few
  pairs (0/o, 1/i/l, vv/w, rn/m), not every possible imitation.
- A proven skill stays proven after later failures; only the score drops.
- Keeping an occupied room lit and comfortable is not a fixed rule.
- The simulator changes temperatures and locks instantly.
- A tie in skills and score is decided by agent id.
