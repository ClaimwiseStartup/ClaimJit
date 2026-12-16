# ClaimJit (Prevo)

Read `HANDOFF.md` first: it says what the app does, where it's deployed, current state, decisions, known bugs and next steps.

## Keep HANDOFF.md current

After any major change, update `HANDOFF.md` in the same piece of work, before calling the task done. A major change is any of these:

- a new or removed feature or page section
- a change to how claims are checked or fixed (rules, payer policies, auto-fix, parser)
- a deploy, hosting, environment-variable or dependency change
- a bug fixed or found
- a decision with a reason worth remembering

What to update:

- Bump the "Last updated" date.
- Fix any section the change makes wrong (Current state, Key decisions, Known bugs, Next steps).
- Refresh "Last 5 changes" from `git log -5` so it always lists the five newest commits.

Copy edits and small styling tweaks don't need an update.

## Working with the owner

The owner isn't a programmer. Explain changes in plain language, preview website changes before pushing, and push to `main` only when they say so: Vercel deploys `main` to the live site automatically.
