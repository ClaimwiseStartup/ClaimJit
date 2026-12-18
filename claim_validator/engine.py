"""Run every check on a claim and return one structured result."""
from . import codesets, fields, rules
from .models import Claim, Issue, ValidationResult, ValidationSummary

SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}


def validate_claim(claim: Claim, coding_only: bool = False) -> ValidationResult:
    """Check a claim end to end.

    coding_only=True skips patient, provider, charge, unit and pointer checks. The
    note-to-codes demo uses it, because a clinical note has codes but no claim header.
    """
    payer, info = rules.resolve_payer(claim.payer)
    dates = [fields.parse_date(ln.date_from) for ln in claim.lines]

    issues: list[Issue] = []
    if not coding_only:
        issues += fields.check_header(claim, info["id"] if info else None, (info or {}).get("member_id_format"))
    issues += fields.check_lines_overall(claim)
    issues += fields.check_diagnoses(claim, dates)
    for i, line in enumerate(claim.lines):
        issues += fields.check_line(claim, i, line, dates[i], coding_only)
    if coding_only and not payer and claim.payer:
        issues.append(fields.issue("warning", "PAYER_UNKNOWN", "payer",
                                   f"We don't have payer-specific rules for '{claim.payer}' yet, so only general checks ran.",
                                   "Pick a listed payer, or ask us to add this payer's policies."))
    issues += rules.evaluate(claim, payer, dates)

    # Stable order: claim-level first, then by line, then most severe first.
    issues.sort(key=lambda x: (x.line if x.line is not None else -1, SEVERITY_ORDER[x.severity]))
    summary = ValidationSummary(
        errors=sum(i.severity == "error" for i in issues),
        warnings=sum(i.severity == "warning" for i in issues),
        info=sum(i.severity == "info" for i in issues),
    )
    return ValidationResult(
        ready_to_submit=summary.errors == 0,
        summary=summary,
        issues=issues,
        payer_matched=payer,
        code_sets=codesets.versions(),
    )
