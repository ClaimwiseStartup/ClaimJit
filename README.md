# ClaimJit (Prevo)

Checks medical claims for problems **before** a practice submits them, so they don't get denied. "ClaimJit" is the code name; customers see **Prevo**.

Two ways in:

1. **Check a claim** (`/check` on the website, `POST /validate` on the API): enter a CMS-1500-style claim and get every problem tied to the exact field and CMS-1500 box, with a fix and the rule's source.
2. **Note to codes** (the demo on the home page, `POST /analyze`): paste a clinical note; Claude reads it into codes, then the same validator checks them and safe modifier fixes are applied automatically.

AI only reads notes. Every decision about a claim is made by deterministic code and data you can audit.

## What gets checked

| Area | Check | Source |
|---|---|---|
| Billing / rendering NPI (33a, 24J) | 10 digits + Luhn check digit | CMS NPI check-digit spec |
| Tax ID (25) | EIN or SSN format | CMS-1500 |
| Member ID (1a) | Present; Medicare MBI format for Medicare | CMS MBI spec |
| Diagnoses (21) | Real, billable ICD-10-CM code for the date of service's fiscal year; duplicates; unused | CDC/NCHS FY2026 + FY2027 files |
| Procedure codes (24D) | CPT format (CPT content is AMA-licensed); HCPCS Level II exists and is active on the date | CMS HCPCS Oct 2026 file |
| Modifiers (24D) | Up to 4, real CPT/HCPCS modifiers, active, no duplicates | CMS HCPCS file |
| Place of service (24B) | Real CMS code | CMS POS code set |
| Pointers, charges, units, dates, totals | Point to a real diagnosis, > 0, valid dates, box 28 matches | CMS-1500 |
| Payer rules | Modifier pairing, bundling, coverage, prior auth, telehealth, visit limits, ABN | `data/payer_rules.json` |

## Layout

```
backend/main.py          API: /validate, /analyze, /payers, /health
backend/ratelimit.py     Per-visitor rate limits
settings.py              Reads and checks environment settings at startup
parser.py                Claude reads a note into codes (structured output)
claim_validator/         The validator: fields.py (form checks), rules.py (payer rules engine),
                         codesets.py (official code lists), engine.py (runs it all)
data/payer_rules.json    Payer rules as data (add a payer or rule here)
data/codesets/           Official code sets, built by scripts/build_codesets.py
tests/                   pytest suite
frontend/                Next.js website (marketing site + /check)
```

## Run it locally

```bash
# API
cp .env.example .env.local          # add your ANTHROPIC_API_KEY, or set NOTE_PARSING_ENABLED=false
pip install -r requirements-dev.txt
uvicorn backend.main:app --reload   # http://127.0.0.1:8000
pytest                              # run the tests
python main.py                      # print checks for two sample claims

# Website
cd frontend
cp .env.example .env.local          # NEXT_PUBLIC_API_URL=http://127.0.0.1:8000
npm install && npm run dev          # http://localhost:3000/check
```

Secrets live only in `.env.local` (gitignored) or the host's environment settings, never in code. The website only knows the API's public address.

## Updating code sets

Download the new files from CDC (ICD-10-CM, every October) or CMS (HCPCS, quarterly), then:

```bash
python scripts/build_codesets.py icd10cm 2028 path/to/icd10cm-codes-2028.txt
python scripts/build_codesets.py hcpcs 2027-01 path/to/HCPC2027_JAN_ANWEB_....txt
```

and update `HCPCS_RELEASE` in `claim_validator/codesets.py`.
