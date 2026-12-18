"""Quick local demo: check two sample claims and print the issues.

    python main.py

Runs without an API key. The automated tests live in tests/ (run `pytest`).
"""
from claim_validator import Claim, validate_claim

BASE = {
    "payer": "BlueCross",
    "patient": {"first_name": "Jane", "last_name": "Sample", "date_of_birth": "1975-03-14", "sex": "F"},
    "insured": {"member_id": "XYZ123456789"},
    "billing_provider": {"name": "Sample Family Practice", "npi": "1234567893", "tax_id": "12-3456789", "tax_id_type": "EIN"},
    "diagnosis_codes": ["M17.11", "I10"],
}

clean = Claim(**BASE, lines=[
    {"date_from": "2026-12-01", "place_of_service": "11", "procedure_code": "99213", "modifiers": ["25"],
     "diagnosis_pointers": ["A", "B"], "charge": 150.00, "units": 1},
    {"date_from": "2026-12-01", "place_of_service": "11", "procedure_code": "20610",
     "diagnosis_pointers": ["A"], "charge": 220.00, "units": 1},
])

flawed = Claim(**{**BASE, "diagnosis_codes": ["M17.1", "I10"]}, lines=[
    {"date_from": "2026-12-01", "place_of_service": "11", "procedure_code": "99213",
     "diagnosis_pointers": ["A", "B"], "charge": 150.00, "units": 1},
    {"date_from": "2026-12-01", "place_of_service": "11", "procedure_code": "20610", "modifiers": ["ZZ"],
     "diagnosis_pointers": ["C"], "charge": 220.00, "units": 0},
])

for name, claim in (("Clean claim", clean), ("Flawed claim", flawed)):
    result = validate_claim(claim)
    print("=" * 70)
    print(f"{name}: {'READY TO SUBMIT' if result.ready_to_submit else 'NEEDS FIXES'}  ({result.summary})")
    for i in result.issues:
        print(f"  [{i.severity.upper():7}] box {i.box or '-':>3}  {i.field}")
        print(f"            {i.message}")
        print(f"            Fix: {i.fix}")
print("=" * 70)
