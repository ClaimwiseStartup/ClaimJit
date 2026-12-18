"""ClaimJit API.

Start it from the repo root with `uvicorn backend.main:app`, or from backend/ with
`uvicorn main:app`. Both work.
"""
import logging
import os
import sys
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (ROOT, os.path.dirname(os.path.abspath(__file__))):
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi import FastAPI, Request  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import JSONResponse  # noqa: E402
from pydantic import BaseModel, Field  # noqa: E402

import settings  # noqa: E402
from claim_validator import Claim, ServiceLine, ValidationResult, validate_claim  # noqa: E402
from claim_validator import codesets, rules  # noqa: E402
from claim_validator.fields import POINTER_LETTERS  # noqa: E402
from parser import NoteParsingError, NoteParsingUnavailable, parse_clinical_note  # noqa: E402
from ratelimit import RateLimiter  # noqa: E402

log = logging.getLogger("claimjit")
logging.basicConfig(level=logging.INFO)

# Check configuration and load code sets before taking any traffic.
try:
    config = settings.get()
except settings.ConfigError as e:
    print(f"\n{e}\n", file=sys.stderr)
    raise SystemExit(1)
codesets.warm()
rules.load()
if not config.note_parsing_enabled:
    log.warning("Note parsing is off (NOTE_PARSING_ENABLED=false). /analyze will return 503.")

app = FastAPI(title="ClaimJit API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.allowed_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

analyze_limit = RateLimiter(config.analyze_per_hour, 3600, "note analysis")
validate_limit = RateLimiter(config.validate_per_minute, 60, "claim check")


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("Unhandled error on %s", request.url.path)
    return JSONResponse(status_code=500, content={"detail": "Something went wrong on our side. The error was logged."})


@app.get("/")
def root():
    return {"status": "running"}


@app.get("/health")
def health():
    return {
        "status": "running",
        "note_parsing_enabled": config.note_parsing_enabled,
        "code_sets": codesets.versions(),
        "rules": len(rules.load()["rules"]),
    }


@app.get("/payers")
def payers():
    return {"payers": rules.payer_names()}


@app.post("/validate", response_model=ValidationResult)
def validate(claim: Claim, request: Request):
    validate_limit.check(request)
    return validate_claim(claim)


class NoteRequest(BaseModel):
    note: str = Field(min_length=1, max_length=20_000)
    payer: str = Field(min_length=1, max_length=100)
    date_of_service: str = Field(default_factory=lambda: date.today().isoformat(), max_length=20)


# What a person has to do for problems that changing a modifier can't fix.
HUMAN_ACTION_BY_CODE = {
    "RULE_PRIOR_AUTH": "Obtain Prior Authorization",
    "RULE_VISIT_LIMIT_AUTH": "Obtain Prior Authorization",
    "RULE_NOT_COVERED": "Coverage Decision Required",
    "RULE_DX_NOT_SUPPORTING": "Review Diagnosis Code",
    "RULE_BUNDLED_PAIR": "Remove Bundled Code",
    "RULE_ABN_MODIFIER": "Confirm Signed ABN",
}


def _claim_from_codes(lines: list[dict], icd: list[str], payer: str, dos: str) -> Claim:
    pointers = list(POINTER_LETTERS[: min(len(icd), 4)])
    return Claim(
        payer=payer,
        diagnosis_codes=icd[:12],
        lines=[ServiceLine(date_from=dos, place_of_service="11", procedure_code=ln["procedure_code"],
                           modifiers=list(ln["modifiers"]), diagnosis_pointers=pointers, units=1)
               for ln in lines],
    )


def _flat_modifiers(lines: list[dict]) -> list[str]:
    out: list[str] = []
    for ln in lines:
        for m in ln["modifiers"]:
            if m not in out:
                out.append(m)
    return out


@app.post("/analyze")
def analyze(body: NoteRequest, request: Request):
    analyze_limit.check(request)
    try:
        parsed = parse_clinical_note(body.note)
    except NoteParsingUnavailable as e:
        return JSONResponse(status_code=503, content={"detail": str(e)})
    except NoteParsingError as e:
        log.warning("Note parsing failed: %s (%s)", e, e.__cause__.__class__.__name__ if e.__cause__ else "")
        return JSONResponse(status_code=502, content={"detail": str(e)})

    lines = [{"procedure_code": ln.procedure_code.strip().upper(),
              "modifiers": [m.strip().upper().lstrip("-") for m in ln.modifiers if m.strip()]} for ln in parsed.lines]
    icd = [c.strip().upper() for c in parsed.icd10_codes if c.strip()]

    first = validate_claim(_claim_from_codes(lines, icd, body.payer, body.date_of_service), coding_only=True)

    # Auto-fix: only add modifiers a rule explicitly suggests. Never remove or change codes.
    fixed = [dict(ln, modifiers=list(ln["modifiers"])) for ln in lines]
    for issue in first.issues:
        ch = issue.suggested_change
        if issue.severity == "error" and ch and "add_modifier" in ch:
            mods = fixed[ch["line"]]["modifiers"]
            if ch["add_modifier"] not in mods and len(mods) < 4:
                mods.append(ch["add_modifier"])

    final = validate_claim(_claim_from_codes(fixed, icd, body.payer, body.date_of_service), coding_only=True)

    def key(i):
        return (i.rule_id or i.code, i.line)

    remaining = {key(i) for i in final.issues if i.severity == "error"}
    auto_fixed = len({key(i) for i in first.issues if i.severity == "error"} - remaining)

    actions, seen = [], set()
    for i in final.issues:
        if i.severity == "info":
            continue
        k = key(i)
        if k in seen:
            continue
        seen.add(k)
        actions.append({
            "action": HUMAN_ACTION_BY_CODE.get(i.code, "Review Code" if not i.rule_id else "Review Required"),
            "detail": f"{i.message} {i.fix}",
            "policy_id": i.rule_id or i.code,
        })

    return {
        "original_codes": {
            "cpt_codes": [ln["procedure_code"] for ln in lines],
            "icd10_codes": icd,
            "modifiers": _flat_modifiers(lines),
            "lines": lines,
            "reasoning": parsed.reasoning,
        },
        "corrected_claim": {
            "cpt_codes": [ln["procedure_code"] for ln in fixed],
            "icd10_codes": icd,
            "modifiers": _flat_modifiers(fixed),
            "lines": fixed,
            "payer": body.payer,
            "date_of_service": body.date_of_service,
        },
        "human_actions": actions,
        "auto_fixed": auto_fixed,
        "remaining_issues": len(actions),
        "ready_to_submit": final.summary.errors == 0 and final.summary.warnings == 0,
        "issues": [i.model_dump() for i in final.issues],
        "payer_matched": final.payer_matched,
    }
