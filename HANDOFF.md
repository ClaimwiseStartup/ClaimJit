# Prevo (ClaimJit) — Handoff

_Last updated: 2026-12-18 (Phase 1: security fixes and real claim checking; on branch `claude/project-thread-3i4q37`, not yet on `main`)_

## What the app does

**Prevo** checks medical claims for problems *before* a practice sends them to the insurer, so they don't get denied. "ClaimJit" is the repo/code name; "Prevo" is the product name customers see. The target customer is an **independent practice** (discovery outreach currently focuses on oncology and nephrology).

How it works. There are two ways in, and both use the same checker:

- **Check a claim** (the `/check` page, `POST /validate`): a biller types in a CMS-1500-style claim (patient, member ID, provider NPI and tax ID, diagnoses, service lines) or uploads it as JSON, picks the payer, and gets every problem tied to the exact box on the form, with a fix and where the rule comes from. "Ready to submit" means zero errors.
- **Note to codes** (the home-page demo, `POST /analyze`): a biller pastes a clinical note, Claude (`claude-haiku-4-5`) reads it into codes per service line, the same checker runs, missing modifiers that a rule names are added automatically, and the claim is re-checked. Anything left becomes an action for a person.

What the checker looks at: NPI check digit, tax ID format, member ID (and the Medicare MBI format), ICD-10-CM codes against the official CDC lists for the date of service's year (FY2026 and FY2027 loaded), CPT format, HCPCS codes and modifiers against the CMS October 2026 file, place of service, units, charges, diagnosis pointers, the box 28 total, and the payer rules in `data/payer_rules.json`.

There are two pieces:

| Piece | What | Where it lives |
|---|---|---|
| **Website** (`frontend/`) | Next.js 16 marketing site with a live demo, denial calculator, sample claim form, code guide and denial playbook | https://claim-jit.vercel.app (Vercel; deploys automatically on every push to `main`) |
| **API** (`backend/main.py` + `claim_validator/` + root `*.py`) | FastAPI server: `POST /validate`, `POST /analyze`, `GET /payers`, `GET /health` | https://claimwise-e9zc.onrender.com (Render) |

- **Repo:** https://github.com/ClaimwiseStartup/ClaimJit
- **Contact on the site:** `team@prevo.ai` (the "Free claim audit" button opens an email to it)

### Where things are

```
backend/main.py            API server: /validate, /analyze (auto-fix), /payers, /health
backend/ratelimit.py       Per-visitor rate limits
settings.py                Reads and checks settings (API key, allowed sites, limits) at startup
parser.py                  Sends the note to Claude, gets codes back (structured output)
claim_validator/           The checker: fields.py (form boxes), rules.py (payer rules engine),
                           codesets.py (official code lists), engine.py (runs everything)
data/payer_rules.json      All payer rules as data (edit to change rules or add a payer)
data/codesets/             Official ICD-10-CM, HCPCS and place-of-service lists
scripts/build_codesets.py  Rebuilds data/codesets/ from new CDC/CMS downloads
tests/                     Automated tests (run `pytest`)
main.py                    Local script that prints checks for two sample claims
.env.example               List of server settings (copy to .env.local)
frontend/app/page.tsx      Home page layout: which sections appear, in order
frontend/app/check/        The "Check a claim" page
frontend/components/       One file per section (ClaimChecker, HeroSection, ProductDemoSection, ...)
frontend/lib/              API address and claim form helpers
```

## Current state

- **Phase 1 is done on branch `claude/project-thread-3i4q37` but not on `main`, so the live site and API don't have it yet.** It was previewed locally (API + site) and all 73 tests pass. Merging to `main` deploys the site on Vercel; Render's auto-deploy from `main` is still unconfirmed.
- **Website: live and working** (still the October version until the merge).
- **API: live and working.** Its health check returns `{"status":"running"}`. It's on Render and goes to sleep when idle; the first request after a quiet period took **~32 seconds** to wake it (checked 2026-12-15).
- **Live demo:** the website's "Try it on a note" section calls the Render API. The address comes from the `NEXT_PUBLIC_API_URL` setting in Vercel. After Phase 1, a production build without that setting fails on purpose instead of silently pointing at `127.0.0.1`.
- **Security (2026-12-18):** an Anthropic key was committed in August (`parser.py` in `dc83078`, `7382a15`, `635ea6f`, `c685ec9`, plus a `.pyc` in `dc83078`) and the repo is public. Ani deleted that key in the Anthropic Console and put a new one in Render on 2026-12-18, so the old one is dead. It is still readable in git history (harmless now). The repo is still public.
- **Search engines are blocked:** `frontend/public/robots.txt` says `Disallow: /`, so Google won't list the site.
- **Stage:** MVP and marketing site. There are no real customers, accounts, logins or saved data. The claim shown on the site is an illustrative, de-identified example.
- **Untracked clutter:** the repo folder holds two old copies of the code from August 2026 (`ClaimJit/` and `n/ClaimJit/`). They aren't part of the repo; ignore them or delete them.

## Key decisions and why

Where the reason isn't written down anywhere, the reason given is inferred and says so.

- **AI only reads the note; fixed rules make the decisions.** Claude turns free text into codes, then plain, predictable code decides what's wrong. *Why (inferred):* billing decisions need to be explainable and repeatable, and an LLM alone isn't auditable.
- **Rules and payer policies are JSON data files, not code.** *Why:* new payers and rules can be added by editing data, without touching the engine (see the README).
- **Only missing modifiers are auto-fixed; everything else goes to a human.** *Why:* prior auth and coverage can't be fixed by changing codes, because someone has to call the payer or make a judgment call.
- **Bundled codes are flagged for a person, not deleted automatically** (decided 2026-12-15). *Why:* removing a billed code changes what the practice gets paid. A biller should confirm which code to keep.
- **"Ready to submit" means the re-checked claim has zero problems left** (2026-12-15). *Why:* the demo used to call flawed claims ready, which would destroy trust with a biller the first time they noticed.
- **Claude Haiku for parsing.** *Why (inferred):* fast and cheap per claim, and the task is extraction, not reasoning.
- **API key kept in environment variables** (`ANTHROPIC_API_KEY`), not in code. Moved there in `6f54596` after it started out hardcoded. Since Phase 1 the API refuses to start, with a plain message, if the key is missing or malformed (unless `NOTE_PARSING_ENABLED=false`), and refuses `*` as an allowed site.
- **One checker for both flows** (2026-12-18). `/analyze` and `/validate` share `claim_validator/`, so the demo and the form can never disagree. *Why:* the old engine only saw a flat list of codes and missed whole classes of errors.
- **Modifiers belong to a service line, not the whole claim** (2026-12-18). *Why:* rules like "modifier 25 on the E/M line" can't be checked otherwise; the old engine passed claims with 25 on the wrong line.
- **Official code lists are bundled as files** (`data/codesets/`), not looked up live. *Why:* checks stay fast, repeatable and work offline; they need a yearly (ICD-10-CM, October) and quarterly (HCPCS) refresh with `scripts/build_codesets.py`.
- **CPT is checked for format only.** *Why:* the CPT code list and descriptions are licensed by the AMA. A license is needed before checking CPT codes exist.
- **Every rule carries a source and a "verified" flag.** The MVP rules are marked `verified: false` until someone checks them against the payer's published policy. *Why:* billers need to trust why something is flagged.
- **Website and API hosted separately** (Vercel for the site, Render for Python). *Why (inferred):* Vercel suits Next.js, and Render runs a FastAPI server easily.
- **Kept off search engines** ("noindex protections for internal MVP", `3a4af25`). *Why:* it was an internal MVP at the time. Revisit now that it's a public marketing site.
- **Stats on the site cite sources** (for example, the calculator uses an 11.81% initial denial rate from Kodiak Solutions, 2024). *Why:* healthcare buyers are skeptical, and unsourced numbers hurt trust.
- **No real patient data anywhere on the site.** All examples are illustrative and de-identified, to avoid HIPAA exposure.

## Known bugs and risks

1. **Live API is still open until Phase 1 is merged:** CORS `*` and no rate limit on Render today. Fixed on the branch (allowed sites + 20 note analyses per visitor per hour, 60 claim checks per minute). The rate limit is in memory, so it resets on restart and won't hold across several Render instances.
2. **Vercel preview deployments can't call the API** after Phase 1, because only `ALLOWED_ORIGINS` sites are allowed (default: `https://claim-jit.vercel.app` and `http://localhost:3000`). Add a preview address to `ALLOWED_ORIGINS` on Render if needed.
3. **Some MVP payer rules look wrong** and are unverified: R003 says Medicare doesn't cover 99211, but Medicare does pay 99211; 90901 and 97150 are covered in many cases too. BCBS-001 was reinterpreted to need 59/X{EPSU} only when another procedure is billed the same day (the old version flagged every 20610). Each rule needs checking against the payer's published policy.
4. **The first demo try after a quiet period is slow** (~30 seconds) while Render wakes up. The site now says so in its error message.
5. **Not real-patient ready:** no HIPAA setup (no BAA with Render/Vercel/Anthropic, no logins, no audit log). The `/check` page tells users not to enter real patient data.
6. **Making the repo private may stop Vercel auto-deploys:** Vercel's free Hobby plan can't deploy private repos owned by a GitHub organization.
7. **Render needs Python 3.10 or newer** for the new code (Render's default is newer, but it hasn't been checked on the live service).
8. **Not verified:** whether the `team@prevo.ai` inbox actually receives mail.

## Next steps

1. **Review and merge Phase 1** (branch `claude/project-thread-3i4q37`) when Ani approves, then confirm Render redeploys and `/health` shows the code sets. Before merging, check Render's `ALLOWED_ORIGINS` (default is fine) and that its start command is `uvicorn backend.main:app` (from the repo root) or `uvicorn main:app` (from `backend/`).
2. Decide on making the repo private (see Known bug 6) and whether to wipe the dead key from history with `git filter-repo` (needs a force-push).
3. **Phase 2:** move payer rules into a database with versions and effective dates; an ingestion job for CMS NCCI, LCD/NCD and payer policy updates; a clearinghouse adapter (Stedi, ClaimRev or Availity) for eligibility (270/271) and 837P submission; 837P and CSV upload; age/sex edits and NCCI MUE unit limits.
4. Verify every MVP rule against the payer's published policy and fix R003 (see Known bug 3).
5. Decide whether the site should show up on Google. If yes, update `robots.txt`.
6. Stop the slow first demo: upgrade the Render plan, or ping the server to keep it awake.
7. Confirm `team@prevo.ai` works, or switch the audit button to a form.
8. Remove the old `ClaimJit/` and `n/` copies from the repo folder.

## Last 5 changes

Newest first:

| Commit | Date | Who | What changed |
|---|---|---|---|
| `ce7ed76` | 2026-12-18 | Claude (for Ani) | **Phase 1** (branch, not on `main`): startup settings check and `.env.example`; CORS limited and rate limits added; clear errors instead of crashes; new `claim_validator/` with CMS-1500 field checks, official ICD-10-CM/HCPCS/POS code sets and a data-driven payer rules engine; `POST /validate`; `/check` claim form page; 4 lint errors fixed; 73 tests. |
| `f99111a` | 2026-12-15 | hacker1234-bot + Claude | `CLAUDE.md`: read `PREVO_BRIEF.md` each session, never edit it, update `HANDOFF.md` after any app change |
| `3542bbc` | 2026-12-15 | hacker1234-bot + Claude | Updated `HANDOFF.md` for the ready-to-submit fix |
| `76c0feb` | 2026-12-15 | hacker1234-bot + Claude | **Demo accuracy fix** (`backend/main.py`): the corrected claim is re-checked, leftover problems become human actions, "ready to submit" requires zero problems, and "auto-corrected" counts only real fixes. |
| `6be7a85` | 2026-12-15 | hacker1234-bot + Claude | Added `HANDOFF.md`, and a rule in `CLAUDE.md` to keep it updated |
