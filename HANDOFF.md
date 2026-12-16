# Prevo (ClaimJit) — Handoff

_Last updated: 2026-12-15_

## What the app does

**Prevo** checks medical claims for problems *before* a practice sends them to the insurer, so they don't get denied. "ClaimJit" is the repo/code name; "Prevo" is the product name customers see. The target customer is an **independent practice** (discovery outreach currently focuses on oncology and nephrology).

How it works:

1. A biller pastes a doctor's clinical note.
2. Claude (`claude-haiku-4-5`) reads the note and pulls out the billing codes (CPT procedure codes, ICD-10 diagnosis codes, modifiers).
3. A fixed rules engine checks those codes against general denial rules (R001–R005) and payer-specific rules (BlueCross, Medicare, United).
4. Problems with a safe fix (a missing modifier -25, -59 or -95) are fixed automatically. Problems that need a person, like prior authorization or a coverage decision, are flagged for a human.
5. The result says whether the claim is ready to submit.

There are two pieces:

| Piece | What | Where it lives |
|---|---|---|
| **Website** (`frontend/`) | Next.js 16 marketing site with a live demo, denial calculator, sample claim form, code guide and denial playbook | https://claim-jit.vercel.app (Vercel; deploys automatically on every push to `main`) |
| **API** (`backend/main.py` + root `*.py`) | FastAPI server with `POST /analyze` | https://claimwise-e9zc.onrender.com (Render) |

- **Repo:** https://github.com/ClaimwiseStartup/ClaimJit
- **Contact on the site:** `team@prevo.ai` (the "Free claim audit" button opens an email to it)

### Where things are

```
backend/main.py        API server: /analyze, auto-fix logic
parser.py              Sends the note to Claude, gets codes back as JSON
rules_engine.py        General denial rules R001–R005
payer_rules.py         Payer-specific checks
data/denial_rules.json     Rule definitions (edit to change rules)
data/payer_policies.json   Payer policies (edit to add a payer)
main.py                Local test script with sample claims
frontend/app/page.tsx  Page layout: which sections appear, in order
frontend/components/   One file per page section (HeroSection, DenialCalculator, ProductDemoSection, CTASection, ...)
```

## Current state

- **Website: live and working.** The latest commit (`1bcd301`) deployed successfully on Vercel.
- **API: live and working.** Its health check returns `{"status":"running"}`. It's on Render and goes to sleep when idle; the first request after a quiet period took **~32 seconds** to wake it (checked 2026-12-15).
- **Live demo:** the website's "Try it on a note" section calls the Render API. The address comes from the `NEXT_PUBLIC_API_URL` setting in Vercel; if that setting is missing, the code falls back to `http://127.0.0.1:8000`, which only works on a developer's own machine.
- **Search engines are blocked:** `frontend/public/robots.txt` says `Disallow: /`, so Google won't list the site.
- **Stage:** MVP and marketing site. There are no real customers, accounts, logins or saved data. The claim shown on the site is an illustrative, de-identified example.
- **Untracked clutter:** the repo folder holds two old copies of the code from August 2026 (`ClaimJit/` and `n/ClaimJit/`). They aren't part of the repo; ignore them or delete them.

## Key decisions and why

Where the reason isn't written down anywhere, the reason given is inferred and says so.

- **AI only reads the note; fixed rules make the decisions.** Claude turns free text into codes, then plain, predictable code decides what's wrong. *Why (inferred):* billing decisions need to be explainable and repeatable, and an LLM alone isn't auditable.
- **Rules and payer policies are JSON data files, not code.** *Why:* new payers and rules can be added by editing data, without touching the engine (see the README).
- **Only missing modifiers are auto-fixed; prior auth and coverage go to a human.** *Why:* those can't be fixed by changing codes, because someone has to call the payer or make a judgment call.
- **Claude Haiku for parsing.** *Why (inferred):* fast and cheap per claim, and the task is extraction, not reasoning.
- **API key kept in environment variables** (`ANTHROPIC_API_KEY`), not in code. Moved there in `6f54596` after it started out hardcoded.
- **Website and API hosted separately** (Vercel for the site, Render for Python). *Why (inferred):* Vercel suits Next.js, and Render runs a FastAPI server easily.
- **Kept off search engines** ("noindex protections for internal MVP", `3a4af25`). *Why:* it was an internal MVP at the time. Revisit now that it's a public marketing site.
- **Stats on the site cite sources** (for example, the calculator uses an 11.81% initial denial rate from Kodiak Solutions, 2024). *Why:* healthcare buyers are skeptical, and unsourced numbers hurt trust.
- **No real patient data anywhere on the site.** All examples are illustrative and de-identified, to avoid HIPAA exposure.

## Known bugs and risks

1. **The "auto-fixed" count and "ready to submit" can be wrong** (`backend/main.py`, `analyze`). `auto_fixed` = all flags minus human actions, so issues that are neither fixed nor sent to a human (for example a bundling problem, R004, or a diagnosis mismatch) are counted as "auto-fixed". `ready_to_submit` only checks for human actions, so a claim with those leftover issues can say ready. The code computes `final_flags` (a re-check after fixing) but never uses it, and it should drive both numbers.
2. **The bundling fix isn't applied.** The README says R004's fix removes the lower-level code, but `auto_fix_claim` only adds modifiers; it never removes codes.
3. **The API has no rate limiting and accepts calls from any website** (CORS `*`). Every `/analyze` call costs Anthropic credits, so anyone who finds the URL can run up the bill. The rate limiting added in `3a4af25` lived in the old `page.tsx` and seems to have been lost in the October redesign. Nothing like it exists in the code now.
4. **The first demo try after a quiet period is slow** (~30 seconds) while Render wakes up. Visitors may give up or see an error.
5. **The API crashes on unexpected AI output.** `parser.py` does `json.loads` on Claude's reply, so a malformed reply makes `/analyze` return a 500 error instead of a friendly message.
6. **Unclear which dependency list Render uses.** `backend/requirements.txt` is empty, and the real list is the root `requirements.txt`. It works today, but it's easy to break.
7. **The README is out of date.** It says the API key is hardcoded (fixed since `6f54596`) and doesn't mention the website at all.
8. **Not verified:** whether the `team@prevo.ai` inbox actually receives mail.

## Next steps

1. Fix the auto-fixed count and ready-to-submit logic (bugs 1 and 2) so the demo never calls a bad claim clean.
2. Add rate limiting and a spending cap to the API, and limit CORS to `claim-jit.vercel.app`.
3. Decide whether the site should show up on Google. If yes, update `robots.txt`.
4. Stop the slow first demo: upgrade the Render plan, or ping the server to keep it awake, or show a "warming up…" message.
5. Confirm `team@prevo.ai` works, or switch the audit button to a form.
6. Update the README to match the current product.
7. Remove the old `ClaimJit/` and `n/` copies from the repo folder.

## Last 5 changes

All by anibhati on 2026-10-20 (newest first):

| Commit | What changed |
|---|---|
| `1bcd301` | **Prevo identity:** highlighter styling, CMS-1500 claim-form motif (`ClaimFormSection`), live-coding hero (`LiveCoder`), denial cost calculator (`DenialCalculator`); removed the old stats section |
| `0fe7fea` | **Cinematic redesign:** background video, editorial typography, product-shell showcase, sourced stats; removed the testimonial and scenarios sections |
| `d232c6e` | **Clinical palette:** new color scheme, window-pane UI frame (`WindowPane`), surgical coding scenario |
| `3a5d44b` | Added clinical photo backgrounds, coding scenarios, code guide, denial playbook; fixed the demo's API call |
| `bf374b2` | Fixed corrupted files by replacing them with the redesigned landing page |
