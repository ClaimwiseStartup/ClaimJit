"""Field-level checks: identifiers, dates, codes, units, charges, pointers.

Each check returns Issues that point at the exact field (and CMS-1500 box) to fix.
"""
import re
from datetime import date, datetime

from . import codesets
from .models import Claim, Issue, RuleSource, ServiceLine

NPI_SOURCE = RuleSource(
    name="CMS: NPI check digit (Luhn formula with prefix 80840)",
    url="https://www.cms.gov/regulations-and-guidance/administrative-simplification/nationalprovidentstand/downloads/npicheckdigit.pdf",
)
MBI_SOURCE = RuleSource(
    name="CMS: Understanding the Medicare Beneficiary Identifier (MBI)",
    url="https://www.cms.gov/medicare/new-medicare-card/understanding-the-mbi.pdf",
)
FORM_SOURCE = RuleSource(
    name="CMS-1500 claim form (02/12)",
    url="https://www.cms.gov/medicare/cms-forms/cms-forms/downloads/cms1500.pdf",
)
ICD_SOURCE = RuleSource(name="CDC/NCHS ICD-10-CM code files", url=codesets.ICD10CM_SOURCE)
HCPCS_SOURCE = RuleSource(name=f"CMS HCPCS quarterly file ({codesets.HCPCS_RELEASE})", url=codesets.HCPCS_SOURCE)
POS_SOURCE = RuleSource(
    name="CMS place of service code set",
    url="https://www.cms.gov/medicare/coding-billing/place-of-service-codes/code-sets",
)

POINTER_LETTERS = "ABCDEFGHIJKL"
MBI_LETTER = "ACDEFGHJKMNPQRTUVWXY"  # A-Z without S, L, O, I, B, Z
_MBI_RE = re.compile(
    rf"^[1-9][{MBI_LETTER}][{MBI_LETTER}0-9][0-9][{MBI_LETTER}][{MBI_LETTER}0-9][0-9][{MBI_LETTER}]{{2}}[0-9]{{2}}$"
)
_ICD_RE = re.compile(r"^[A-Z][0-9][0-9A-Z][0-9A-Z]{0,4}$")
_HCPCS2_RE = re.compile(r"^[A-V][0-9]{4}$")


def issue(severity, code, field, message, fix, *, line=None, box=None, source=None) -> Issue:
    return Issue(severity=severity, code=code, field=field, line=line, box=box,
                 message=message, fix=fix, source=source)


def blank(v) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


def parse_date(v: str | None) -> date | None:
    if blank(v):
        return None
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(v.strip(), fmt).date()
        except ValueError:
            pass
    return None


def normalize_icd(code: str) -> str:
    return re.sub(r"[\s.]", "", code or "").upper()


def npi_is_valid(npi: str) -> bool:
    """Luhn check over 80840 + the first 9 digits, per the CMS NPI spec."""
    if not re.fullmatch(r"\d{10}", npi):
        return False
    total = 24  # the constant contributed by the 80840 prefix
    for i, ch in enumerate(reversed(npi[:9])):
        d = int(ch)
        if i % 2 == 0:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return (10 - total % 10) % 10 == int(npi[9])


def check_npi(value, field, box, required, line=None) -> list[Issue]:
    if blank(value):
        if not required:
            return []
        return [issue("error", "NPI_MISSING", field, "The NPI is missing.",
                      "Enter the provider's 10-digit National Provider Identifier.", line=line, box=box,
                      source=FORM_SOURCE)]
    v = value.strip()
    if not re.fullmatch(r"\d{10}", v):
        return [issue("error", "NPI_FORMAT", field, f"NPI '{v}' must be exactly 10 digits.",
                      "Enter the 10-digit NPI with no spaces or dashes.", line=line, box=box, source=NPI_SOURCE)]
    if not npi_is_valid(v):
        return [issue("error", "NPI_CHECK_DIGIT", field, f"NPI '{v}' fails the check-digit test, so it is not a real NPI.",
                      "Re-check the NPI against the NPPES registry; one digit is probably mistyped.",
                      line=line, box=box, source=NPI_SOURCE)]
    return []


def check_header(claim: Claim, payer_id: str | None, member_id_format: str | None) -> list[Issue]:
    out: list[Issue] = []
    p, ins, bp = claim.patient, claim.insured, claim.billing_provider

    # Box 1a: member ID
    mid = (ins.member_id or "").strip().upper().replace("-", "").replace(" ", "")
    if not mid:
        out.append(issue("error", "MEMBER_ID_MISSING", "insured.member_id", "The insured's member ID is missing.",
                         "Copy the member ID from the patient's insurance card.", box="1a", source=FORM_SOURCE))
    elif member_id_format == "MBI":
        if not _MBI_RE.match(mid):
            out.append(issue("error", "MBI_FORMAT", "insured.member_id",
                             f"'{ins.member_id}' is not a valid Medicare Beneficiary Identifier (MBI).",
                             "An MBI has 11 characters like 1EG4-TE5-MK73 and never uses the letters S, L, O, I, B or Z. "
                             "Check the patient's red, white and blue Medicare card.", box="1a", source=MBI_SOURCE))
    elif not re.fullmatch(r"[A-Z0-9]{2,30}", mid):
        out.append(issue("error", "MEMBER_ID_FORMAT", "insured.member_id",
                         f"Member ID '{ins.member_id}' has characters payers don't accept.",
                         "Use only the letters and numbers printed on the card.", box="1a", source=FORM_SOURCE))

    # Box 2 / 3: patient
    for f, label in (("last_name", "last name"), ("first_name", "first name")):
        if blank(getattr(p, f)):
            out.append(issue("error", "PATIENT_NAME_MISSING", f"patient.{f}", f"The patient's {label} is missing.",
                             "Enter the name exactly as it appears on the insurance card.", box="2", source=FORM_SOURCE))
    dob = parse_date(p.date_of_birth)
    if blank(p.date_of_birth):
        out.append(issue("error", "DOB_MISSING", "patient.date_of_birth", "The patient's date of birth is missing.",
                         "Enter the date of birth as YYYY-MM-DD.", box="3", source=FORM_SOURCE))
    elif dob is None:
        out.append(issue("error", "DOB_FORMAT", "patient.date_of_birth", f"'{p.date_of_birth}' is not a valid date.",
                         "Enter the date of birth as YYYY-MM-DD.", box="3", source=FORM_SOURCE))
    elif dob > date.today():
        out.append(issue("error", "DOB_FUTURE", "patient.date_of_birth", "The date of birth is in the future.",
                         "Correct the date of birth.", box="3", source=FORM_SOURCE))
    sex = (p.sex or "").strip().upper()
    if not sex:
        out.append(issue("error", "SEX_MISSING", "patient.sex", "The patient's sex is missing.",
                         "Select M, F or U (unknown).", box="3", source=FORM_SOURCE))
    elif sex not in ("M", "F", "U"):
        out.append(issue("error", "SEX_INVALID", "patient.sex", f"'{p.sex}' is not an accepted value.",
                         "Use M, F or U (unknown).", box="3", source=FORM_SOURCE))

    # Box 25: tax ID
    tin = (bp.tax_id or "").strip()
    digits = re.sub(r"\D", "", tin)
    kind = (bp.tax_id_type or "").strip().upper()
    if not tin:
        out.append(issue("error", "TAX_ID_MISSING", "billing_provider.tax_id", "The federal tax ID is missing.",
                         "Enter the practice's 9-digit EIN (or the provider's SSN if billing as an individual).",
                         box="25", source=FORM_SOURCE))
    elif not re.fullmatch(r"\d{2}-?\d{7}|\d{3}-?\d{2}-?\d{4}", tin) or len(set(digits)) == 1:
        out.append(issue("error", "TAX_ID_FORMAT", "billing_provider.tax_id", f"Tax ID '{tin}' is not a valid EIN or SSN.",
                         "An EIN looks like 12-3456789 and an SSN like 123-45-6789.", box="25", source=FORM_SOURCE))
    if tin and kind not in ("EIN", "SSN"):
        out.append(issue("warning", "TAX_ID_TYPE", "billing_provider.tax_id_type",
                         "Box 25 needs the EIN or SSN box checked.", "Choose EIN or SSN.", box="25", source=FORM_SOURCE))

    # Box 33 / 33a: billing provider
    if blank(bp.name):
        out.append(issue("error", "BILLING_NAME_MISSING", "billing_provider.name", "The billing provider's name is missing.",
                         "Enter the practice name as registered with the payer.", box="33", source=FORM_SOURCE))
    out += check_npi(bp.npi, "billing_provider.npi", "33a", required=True)

    if blank(claim.payer):
        out.append(issue("error", "PAYER_MISSING", "payer", "No payer is selected.",
                         "Choose the insurance company this claim goes to.", source=FORM_SOURCE))
    elif payer_id is None:
        out.append(issue("warning", "PAYER_UNKNOWN", "payer",
                         f"We don't have payer-specific rules for '{claim.payer}' yet, so only general checks ran.",
                         "Pick a listed payer, or ask us to add this payer's policies."))
    return out


def check_diagnoses(claim: Claim, line_dates: list[date | None]) -> list[Issue]:
    out: list[Issue] = []
    dx = claim.diagnosis_codes
    if not dx:
        return [issue("error", "DX_MISSING", "diagnosis_codes", "The claim has no diagnosis codes.",
                      "Enter at least one ICD-10-CM diagnosis code in box 21.", box="21", source=FORM_SOURCE)]
    if len(dx) > 12:
        out.append(issue("error", "DX_TOO_MANY", "diagnosis_codes", "A claim can carry at most 12 diagnosis codes.",
                         "Keep the 12 most relevant diagnoses.", box="21", source=FORM_SOURCE))

    # Which date decides the code set for each diagnosis: the earliest line that points to it.
    when: dict[int, date] = {}
    for li, line in enumerate(claim.lines):
        d = line_dates[li]
        if d is None:
            continue
        for ptr in line.diagnosis_pointers:
            idx = pointer_index(ptr)
            if idx is not None and (idx not in when or d < when[idx]):
                when[idx] = d
    fallback = min((d for d in line_dates if d), default=date.today())

    seen: dict[str, int] = {}
    unavailable: set[int] = set()
    for i, raw in enumerate(dx[:12]):
        field = f"diagnosis_codes[{i}]"
        letter = POINTER_LETTERS[i]
        code = normalize_icd(raw)
        if not code:
            out.append(issue("error", "DX_BLANK", field, f"Diagnosis {letter} is blank.",
                             "Enter a code or remove the empty row.", box="21", source=FORM_SOURCE))
            continue
        if code in seen:
            out.append(issue("error", "DX_DUPLICATE", field,
                             f"Diagnosis {letter} ({raw}) repeats diagnosis {POINTER_LETTERS[seen[code]]}.",
                             "Remove the duplicate and update any pointers to it.", box="21", source=FORM_SOURCE))
            continue
        seen[code] = i
        if not _ICD_RE.match(code):
            out.append(issue("error", "DX_FORMAT", field, f"'{raw}' is not shaped like an ICD-10-CM code.",
                             "ICD-10-CM codes start with a letter, then a digit, e.g. M17.11 or I10.",
                             box="21", source=ICD_SOURCE))
            continue
        fy = codesets.fiscal_year(when.get(i, fallback))
        year = codesets.icd10cm(fy)
        if year is None:
            unavailable.add(fy)
            continue
        if code in year.codes:
            continue
        if code in year.prefixes:
            out.append(issue("error", "DX_NOT_BILLABLE", field,
                             f"'{raw}' is a category, not a billable code. It needs more characters (FY{fy} code set).",
                             "Pick the more specific code under this category that matches the documentation.",
                             box="21", source=ICD_SOURCE))
        else:
            out.append(issue("error", "DX_INVALID", field,
                             f"'{raw}' is not a valid ICD-10-CM code for dates of service in FY{fy}.",
                             "Check the code for typos, or whether it was deleted or replaced in this year's update.",
                             box="21", source=ICD_SOURCE))
    for fy in sorted(unavailable):
        out.append(issue("warning", "DX_CODESET_UNAVAILABLE", "diagnosis_codes",
                         f"We don't have the FY{fy} ICD-10-CM code set loaded, so some diagnosis codes weren't checked.",
                         "Check those codes manually, or ask us to load that year's code set.", box="21"))

    pointed = {pointer_index(p) for line in claim.lines for p in line.diagnosis_pointers}
    for i in range(min(len(dx), 12)):
        if i not in pointed and normalize_icd(dx[i]):
            out.append(issue("warning", "DX_UNUSED", f"diagnosis_codes[{i}]",
                             f"Diagnosis {POINTER_LETTERS[i]} ({dx[i]}) isn't linked to any service line.",
                             "Point at least one line to it in box 24E, or remove it.", box="21"))
    return out


def pointer_index(ptr: str) -> int | None:
    p = (ptr or "").strip().upper()
    if len(p) == 1 and p in POINTER_LETTERS:
        return POINTER_LETTERS.index(p)
    if p.isdigit() and 1 <= int(p) <= 12:
        return int(p) - 1
    return None


def procedure_kind(code: str) -> str | None:
    if re.fullmatch(r"\d{5}", code):
        return "cpt"
    if re.fullmatch(r"\d{4}F", code):
        return "cpt_cat2"
    if re.fullmatch(r"\d{4}T", code):
        return "cpt_cat3"
    if _HCPCS2_RE.match(code):
        return "hcpcs"
    return None


def _active(entry, dos: date | None) -> str | None:
    """Return why an HCPCS entry isn't valid on the date, or None if it is."""
    if dos is None:
        return None
    d = dos.strftime("%Y%m%d")
    if entry.added and d < entry.added:
        return f"it only became valid on {entry.added[:4]}-{entry.added[4:6]}-{entry.added[6:]}"
    if entry.terminated and d > entry.terminated:
        return f"it was discontinued on {entry.terminated[:4]}-{entry.terminated[4:6]}-{entry.terminated[6:]}"
    return None


def check_line(claim: Claim, li: int, line: ServiceLine, dos: date | None, coding_only: bool) -> list[Issue]:
    out: list[Issue] = []
    f = f"lines[{li}]"
    n = li + 1

    # 24A dates
    if not coding_only:
        if blank(line.date_from):
            out.append(issue("error", "DOS_MISSING", f"{f}.date_from", f"Line {n} has no date of service.",
                             "Enter the date the service was performed.", line=li, box="24A", source=FORM_SOURCE))
        elif dos is None:
            out.append(issue("error", "DOS_FORMAT", f"{f}.date_from", f"Line {n}: '{line.date_from}' is not a valid date.",
                             "Use YYYY-MM-DD.", line=li, box="24A", source=FORM_SOURCE))
        elif dos > date.today():
            out.append(issue("error", "DOS_FUTURE", f"{f}.date_from", f"Line {n}'s date of service is in the future.",
                             "Claims can only be billed after the service happens.", line=li, box="24A"))
        if not blank(line.date_to):
            dto = parse_date(line.date_to)
            if dto is None:
                out.append(issue("error", "DOS_FORMAT", f"{f}.date_to", f"Line {n}: '{line.date_to}' is not a valid date.",
                                 "Use YYYY-MM-DD.", line=li, box="24A", source=FORM_SOURCE))
            elif dos and dto < dos:
                out.append(issue("error", "DOS_RANGE", f"{f}.date_to", f"Line {n}'s end date is before its start date.",
                                 "Swap or correct the dates.", line=li, box="24A", source=FORM_SOURCE))
        dob = parse_date(claim.patient.date_of_birth)
        if dob and dos and dos < dob:
            out.append(issue("error", "DOS_BEFORE_BIRTH", f"{f}.date_from",
                             f"Line {n}'s date of service is before the patient's date of birth.",
                             "Correct the date of service or the date of birth.", line=li, box="24A"))

        # 24B place of service
        pos = (line.place_of_service or "").strip()
        if not pos:
            out.append(issue("error", "POS_MISSING", f"{f}.place_of_service", f"Line {n} has no place of service.",
                             "Enter the 2-digit place of service code, e.g. 11 for office.", line=li, box="24B",
                             source=POS_SOURCE))
        elif pos.zfill(2) not in codesets.place_of_service():
            out.append(issue("error", "POS_INVALID", f"{f}.place_of_service",
                             f"Line {n}: '{pos}' is not a CMS place of service code.",
                             "Use a 2-digit code from the CMS list, e.g. 11 office, 02 or 10 telehealth, 22 outpatient hospital.",
                             line=li, box="24B", source=POS_SOURCE))

    # 24D procedure code
    code = (line.procedure_code or "").strip().upper()
    kind = procedure_kind(code) if code else None
    if not code:
        out.append(issue("error", "PROC_MISSING", f"{f}.procedure_code", f"Line {n} has no procedure code.",
                         "Enter the CPT or HCPCS code for the service.", line=li, box="24D", source=FORM_SOURCE))
    elif kind is None:
        out.append(issue("error", "PROC_FORMAT", f"{f}.procedure_code",
                         f"Line {n}: '{line.procedure_code}' is not shaped like a CPT or HCPCS code.",
                         "CPT codes are 5 digits (e.g. 99213); HCPCS codes are a letter plus 4 digits (e.g. J1100).",
                         line=li, box="24D", source=FORM_SOURCE))
    elif kind == "hcpcs":
        entry = codesets.hcpcs_code(code)
        if entry is None:
            out.append(issue("error", "HCPCS_INVALID", f"{f}.procedure_code",
                             f"Line {n}: {code} is not in the CMS HCPCS Level II code set.",
                             "Check the code for typos.", line=li, box="24D", source=HCPCS_SOURCE))
        elif why := _active(entry, dos):
            out.append(issue("error", "HCPCS_INACTIVE", f"{f}.procedure_code",
                             f"Line {n}: {code} isn't valid on this date of service because {why}.",
                             "Use the code that was in effect on the date of service.", line=li, box="24D",
                             source=HCPCS_SOURCE))

    # 24D modifiers
    mods = [m.strip().upper() for m in line.modifiers if m and m.strip()]
    if len(mods) > 4:
        out.append(issue("error", "MOD_TOO_MANY", f"{f}.modifiers", f"Line {n} has {len(mods)} modifiers; the form holds 4.",
                         "Keep the 4 that affect payment most, pricing modifiers first.", line=li, box="24D",
                         source=FORM_SOURCE))
    seen = set()
    for mi, m in enumerate(mods):
        mf = f"{f}.modifiers[{mi}]"
        if m in seen:
            out.append(issue("error", "MOD_DUPLICATE", mf, f"Line {n}: modifier {m} is listed twice.",
                             "Remove the duplicate.", line=li, box="24D"))
            continue
        seen.add(m)
        if not re.fullmatch(r"[A-Z0-9]{2}", m):
            out.append(issue("error", "MOD_FORMAT", mf, f"Line {n}: modifier '{m}' must be 2 letters or digits.",
                             "Enter the modifier without the dash, e.g. 25 not -25.", line=li, box="24D"))
        elif m in codesets.CPT_MODIFIERS:
            continue
        else:
            entry = codesets.hcpcs_modifier(m)
            if entry is None:
                out.append(issue("error", "MOD_INVALID", mf, f"Line {n}: '{m}' is not a recognized CPT or HCPCS modifier.",
                                 "Check the modifier for typos.", line=li, box="24D", source=HCPCS_SOURCE))
            elif why := _active(entry, dos):
                out.append(issue("error", "MOD_INACTIVE", mf, f"Line {n}: modifier {m} isn't valid because {why}.",
                                 "Use a modifier in effect on the date of service.", line=li, box="24D",
                                 source=HCPCS_SOURCE))

    if coding_only:
        return out

    # 24E diagnosis pointers
    ptrs = [p for p in line.diagnosis_pointers if p and p.strip()]
    if not ptrs:
        out.append(issue("error", "PTR_MISSING", f"{f}.diagnosis_pointers", f"Line {n} doesn't point to any diagnosis.",
                         "Enter the letter (A-L) of the diagnosis that supports this service.", line=li, box="24E",
                         source=FORM_SOURCE))
    if len(ptrs) > 4:
        out.append(issue("error", "PTR_TOO_MANY", f"{f}.diagnosis_pointers", f"Line {n} has more than 4 diagnosis pointers.",
                         "Keep up to 4, the primary diagnosis first.", line=li, box="24E", source=FORM_SOURCE))
    seen_p = set()
    for pi, p in enumerate(ptrs):
        pf = f"{f}.diagnosis_pointers[{pi}]"
        idx = pointer_index(p)
        if idx is None:
            out.append(issue("error", "PTR_FORMAT", pf, f"Line {n}: pointer '{p}' must be a letter A-L.",
                             "Use the letter next to the diagnosis in box 21.", line=li, box="24E", source=FORM_SOURCE))
        elif idx >= len(claim.diagnosis_codes) or not normalize_icd(claim.diagnosis_codes[idx]):
            out.append(issue("error", "PTR_DANGLING", pf,
                             f"Line {n} points to diagnosis {POINTER_LETTERS[idx]}, but box 21 has no diagnosis {POINTER_LETTERS[idx]}.",
                             "Point to a diagnosis that is filled in, or add the missing diagnosis.", line=li, box="24E"))
        elif idx in seen_p:
            out.append(issue("error", "PTR_DUPLICATE", pf, f"Line {n} points to diagnosis {POINTER_LETTERS[idx]} twice.",
                             "Remove the duplicate pointer.", line=li, box="24E"))
        else:
            seen_p.add(idx)

    # 24F charges
    if line.charge is None:
        out.append(issue("error", "CHARGE_MISSING", f"{f}.charge", f"Line {n} has no charge.",
                         "Enter the practice's billed amount for this line.", line=li, box="24F", source=FORM_SOURCE))
    elif line.charge < 0:
        out.append(issue("error", "CHARGE_NEGATIVE", f"{f}.charge", f"Line {n}'s charge is negative.",
                         "Charges must be zero or more.", line=li, box="24F"))
    elif line.charge == 0 and kind != "cpt_cat2":
        out.append(issue("error", "CHARGE_ZERO", f"{f}.charge", f"Line {n} is billed at $0.00.",
                         "Enter the billed amount. Only tracking codes (CPT Category II) are billed at $0.00.",
                         line=li, box="24F"))
    elif round(line.charge, 2) != line.charge:
        out.append(issue("error", "CHARGE_FORMAT", f"{f}.charge", f"Line {n}'s charge has more than 2 decimal places.",
                         "Round to cents.", line=li, box="24F"))

    # 24G units
    if line.units is None:
        out.append(issue("error", "UNITS_MISSING", f"{f}.units", f"Line {n} has no units.",
                         "Enter how many units were provided (usually 1).", line=li, box="24G", source=FORM_SOURCE))
    elif line.units <= 0:
        out.append(issue("error", "UNITS_INVALID", f"{f}.units", f"Line {n}'s units must be more than zero.",
                         "Enter the number of units provided.", line=li, box="24G"))
    elif line.units != int(line.units):
        out.append(issue("warning", "UNITS_FRACTION", f"{f}.units", f"Line {n} bills a fraction of a unit.",
                         "Most payers only accept whole units except for anesthesia minutes and some drugs.",
                         line=li, box="24G"))

    # 24J rendering provider
    out += check_npi(line.rendering_npi, f"{f}.rendering_npi", "24J", required=False, line=li)
    return out


def check_lines_overall(claim: Claim) -> list[Issue]:
    out: list[Issue] = []
    n = len(claim.lines)
    if n == 0:
        out.append(issue("error", "LINES_MISSING", "lines", "The claim has no service lines.",
                         "Add at least one service line in box 24.", box="24", source=FORM_SOURCE))
    elif n > 50:
        out.append(issue("error", "LINES_TOO_MANY", "lines", "Electronic claims (837P) allow at most 50 service lines.",
                         "Split the services across more than one claim.", box="24"))
    elif n > 6:
        out.append(issue("info", "LINES_PAPER_LIMIT", "lines",
                         f"This claim has {n} lines. A paper CMS-1500 holds 6, so it would need {-(-n // 6)} forms.",
                         "Submit electronically, or split it into claims of 6 lines.", box="24", source=FORM_SOURCE))
    charges = [ln.charge for ln in claim.lines]
    if claim.total_charge is not None and all(c is not None for c in charges):
        total = round(sum(charges), 2)
        if abs(total - claim.total_charge) >= 0.005:
            out.append(issue("error", "TOTAL_MISMATCH", "total_charge",
                             f"Total charge ${claim.total_charge:,.2f} doesn't match the line charges (${total:,.2f}).",
                             f"Set the total charge in box 28 to ${total:,.2f}.", box="28"))
    return out
