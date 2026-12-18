import copy

from claim_validator import Claim, validate_claim

CLEAN = {
    "payer": "BlueCross",
    "patient": {"first_name": "Jane", "last_name": "Sample", "date_of_birth": "1975-03-14", "sex": "F"},
    "insured": {"member_id": "XYZ123456789"},
    "billing_provider": {"name": "Sample Family Practice", "npi": "1234567893", "tax_id": "12-3456789", "tax_id_type": "EIN"},
    "diagnosis_codes": ["M17.11", "I10"],
    "total_charge": 370.00,
    "lines": [
        {"date_from": "2026-12-01", "place_of_service": "11", "procedure_code": "99213", "modifiers": ["25"],
         "diagnosis_pointers": ["A", "B"], "charge": 150.00, "units": 1, "rendering_npi": "1245319599"},
        {"date_from": "2026-12-01", "place_of_service": "11", "procedure_code": "20610",
         "diagnosis_pointers": ["A"], "charge": 220.00, "units": 1},
    ],
}


def claim(**changes) -> dict:
    c = copy.deepcopy(CLEAN)
    c.update(changes)
    return c


def run(data: dict):
    return validate_claim(Claim(**data))


def codes(result, severity=None) -> set[str]:
    return {i.code for i in result.issues if severity is None or i.severity == severity}


def at(result, code):
    return [i for i in result.issues if i.code == code]
