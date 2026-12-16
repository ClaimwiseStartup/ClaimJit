# ClaimJit (Prevo)

## Rules

1. **Read `PREVO_BRIEF.md` at the start of every session**, before doing anything else. If it doesn't exist yet, say so and carry on.
2. **Never edit `PREVO_BRIEF.md`.** It belongs to the owner. Don't change, move, rename or delete it, even if it looks wrong or out of date. If something in it seems wrong, tell the owner instead.
3. **Update `HANDOFF.md` after any change to the app**, as part of the same piece of work, before calling the task done. That includes code, content, design, rules, data, config, deploys and dependencies, and a bug found or fixed.

Then read `HANDOFF.md`: it says what the app does, where it's deployed, current state, decisions, known bugs and next steps.

## How to update HANDOFF.md

- Bump the "Last updated" date.
- Fix any section the change makes wrong (Current state, Key decisions, Known bugs, Next steps).
- Refresh "Last 5 changes" from `git log -5` so it always lists the five newest commits.

## Working with the owner

The owner isn't a programmer. Explain changes in plain language, preview website changes before pushing, and push to `main` only when they say so: Vercel deploys `main` to the live site automatically.
