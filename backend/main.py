from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import sys
import os

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rules_engine import load_rules, check_claim
from payer_rules import load_payer_policies, check_payer_policies
from parser import parse_clinical_note

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

rules = load_rules()
payer_policies = load_payer_policies()

class NoteRequest(BaseModel):
    note: str
    payer: str
    date_of_service: str

# Modifiers we can safely add automatically, keyed by how the rule's fix text names them.
AUTO_FIX_MODIFIERS = ["25", "59", "95"]

# What a person has to do for problems we can't fix by changing the claim.
HUMAN_ACTION_BY_TYPE = {
    "PRIOR_AUTH_REQUIRED": "Obtain Prior Authorization",
    "NOT_COVERED": "Coverage Decision Required",
}
HUMAN_ACTION_BY_RULE = {
    "R002": "Review Diagnosis Code",
    "R003": "Coverage Decision Required",
    "R004": "Remove Bundled Code",
    "R005": "Obtain Prior Authorization",
}


def flag_id(flag):
    return flag.get("policy_id") or flag.get("rule_id", "")


def auto_fix_claim(claim, flags):
    """Add missing modifiers that a flag asks for. Never removes or changes codes."""
    fixed = claim.copy()
    modifiers = list(fixed.get("modifiers", []))

    for flag in flags:
        fix = flag.get("fix", "")
        if "modifier" not in fix.lower():
            continue
        for mod in AUTO_FIX_MODIFIERS:
            if f"-{mod}" in fix and mod not in modifiers:
                modifiers.append(mod)

    fixed["modifiers"] = modifiers
    return fixed


def human_actions_for(flags):
    """One action per problem still on the claim after auto-fixing."""
    actions, seen = [], set()
    for flag in flags:
        fid = flag_id(flag)
        if fid in seen:
            continue
        seen.add(fid)
        action = (HUMAN_ACTION_BY_TYPE.get(flag.get("type"))
                  or HUMAN_ACTION_BY_RULE.get(flag.get("rule_id"))
                  or "Review Required")
        actions.append({"action": action, "detail": flag["fix"], "policy_id": fid})
    return actions

@app.get("/")
def root():
    return {"status": "running"}

@app.post("/analyze")
def analyze(request: NoteRequest):
    extracted = parse_clinical_note(request.note)

    claim = {
        "cpt_codes": extracted["cpt_codes"],
        "icd10_codes": extracted["icd10_codes"],
        "modifiers": extracted.get("modifiers", []),
        "payer": request.payer,
        "date_of_service": request.date_of_service
    }

    def all_flags(c):
        return check_claim(c, rules) + check_payer_policies(c, payer_policies)

    original_flags = all_flags(claim)
    corrected_claim = auto_fix_claim(claim, original_flags)

    # Re-check the corrected claim: whatever is still flagged needs a person.
    final_flags = all_flags(corrected_claim)
    human_actions = human_actions_for(final_flags)

    original_ids = {flag_id(f) for f in original_flags}
    remaining_ids = {flag_id(f) for f in final_flags}
    auto_fixed_count = len(original_ids - remaining_ids)

    return {
        "original_codes": extracted,
        "corrected_claim": corrected_claim,
        "human_actions": human_actions,
        "auto_fixed": auto_fixed_count,
        "remaining_issues": len(human_actions),
        "ready_to_submit": len(final_flags) == 0
    }
