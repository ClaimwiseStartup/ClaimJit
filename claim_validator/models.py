"""The claim we accept and the result we return.

Field names follow the CMS-1500 (02/12) paper form; the box number is noted on each
field so billers can map an error straight to the box they need to fix. Every field
is optional at the parsing stage on purpose: a missing value becomes a validation
issue pointing at that field, instead of a bare 422 the user can't act on.
"""
from typing import Literal, Optional

from pydantic import BaseModel, Field

Severity = Literal["error", "warning", "info"]


class Patient(BaseModel):
    first_name: Optional[str] = None  # box 2
    last_name: Optional[str] = None  # box 2
    date_of_birth: Optional[str] = None  # box 3, YYYY-MM-DD
    sex: Optional[str] = None  # box 3, M / F / U


class Insured(BaseModel):
    member_id: Optional[str] = None  # box 1a
    group_number: Optional[str] = None  # box 11


class BillingProvider(BaseModel):
    name: Optional[str] = None  # box 33
    npi: Optional[str] = None  # box 33a
    tax_id: Optional[str] = None  # box 25
    tax_id_type: Optional[str] = None  # box 25 checkbox: EIN or SSN


class ServiceLine(BaseModel):
    date_from: Optional[str] = None  # box 24A
    date_to: Optional[str] = None  # box 24A
    place_of_service: Optional[str] = None  # box 24B
    procedure_code: Optional[str] = None  # box 24D, CPT or HCPCS
    modifiers: list[str] = Field(default_factory=list)  # box 24D, up to 4
    diagnosis_pointers: list[str] = Field(default_factory=list)  # box 24E, letters A-L
    charge: Optional[float] = None  # box 24F, dollars
    units: Optional[float] = None  # box 24G
    rendering_npi: Optional[str] = None  # box 24J


class Claim(BaseModel):
    payer: Optional[str] = None
    patient: Patient = Field(default_factory=Patient)
    insured: Insured = Field(default_factory=Insured)
    billing_provider: BillingProvider = Field(default_factory=BillingProvider)
    diagnosis_codes: list[str] = Field(default_factory=list)  # box 21 A-L
    prior_auth_number: Optional[str] = None  # box 23
    total_charge: Optional[float] = None  # box 28
    lines: list[ServiceLine] = Field(default_factory=list)  # box 24, rows 1-6
    # Not on the paper form, but needed by some payer rules.
    abn_on_file: Optional[bool] = None
    therapy_visits_to_date: Optional[int] = None


class RuleSource(BaseModel):
    name: str
    url: Optional[str] = None


class Issue(BaseModel):
    severity: Severity
    code: str  # stable machine code, e.g. NPI_CHECK_DIGIT
    field: str  # path into the claim, e.g. lines[1].modifiers[0]
    line: Optional[int] = None  # 0-based service line, if the issue is on one
    box: Optional[str] = None  # CMS-1500 box, e.g. "24D"
    message: str
    fix: str
    rule_id: Optional[str] = None
    carc: Optional[str] = None  # likely denial reason (Claim Adjustment Reason Code)
    source: Optional[RuleSource] = None
    rule_verified: Optional[bool] = None
    # A change that safely fixes the issue, e.g. {"line": 0, "add_modifier": "25"}.
    suggested_change: Optional[dict] = None


class ValidationSummary(BaseModel):
    errors: int
    warnings: int
    info: int


class ValidationResult(BaseModel):
    ready_to_submit: bool
    summary: ValidationSummary
    issues: list[Issue]
    payer_matched: Optional[str] = None
    code_sets: dict[str, str]
