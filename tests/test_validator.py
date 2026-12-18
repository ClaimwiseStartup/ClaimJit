import copy

import pytest

from claim_validator.fields import npi_is_valid
from helpers import CLEAN, at, claim, codes, run


def test_clean_claim_is_ready():
    r = run(CLEAN)
    assert r.ready_to_submit, [i.message for i in r.issues]
    assert r.summary.errors == 0 and r.summary.warnings == 0
    assert r.payer_matched == "BlueCross"


def test_empty_claim_reports_every_required_field():
    r = run({})
    assert not r.ready_to_submit
    assert {"PAYER_MISSING", "MEMBER_ID_MISSING", "PATIENT_NAME_MISSING", "DOB_MISSING", "SEX_MISSING",
            "TAX_ID_MISSING", "NPI_MISSING", "BILLING_NAME_MISSING", "DX_MISSING", "LINES_MISSING"} <= codes(r, "error")


# --- identifiers -------------------------------------------------------------

@pytest.mark.parametrize("npi,ok", [("1234567893", True), ("1245319599", True), ("1234567890", False), ("0000000000", False)])
def test_npi_check_digit(npi, ok):
    assert npi_is_valid(npi) is ok


def test_bad_billing_npi_points_at_box_33a():
    d = claim(); d["billing_provider"]["npi"] = "1234567890"
    [i] = at(run(d), "NPI_CHECK_DIGIT")
    assert i.field == "billing_provider.npi" and i.box == "33a" and i.severity == "error"


def test_bad_rendering_npi_points_at_its_line():
    d = claim(); d["lines"][1]["rendering_npi"] = "12345"
    [i] = at(run(d), "NPI_FORMAT")
    assert i.field == "lines[1].rendering_npi" and i.line == 1 and i.box == "24J"


@pytest.mark.parametrize("tin,ok", [("12-3456789", True), ("123456789", True), ("123-45-6789", True),
                                     ("12-345678", False), ("111111111", False), ("AB-1234567", False)])
def test_tax_id_format(tin, ok):
    d = claim(); d["billing_provider"]["tax_id"] = tin
    assert ("TAX_ID_FORMAT" not in codes(run(d))) is ok


@pytest.mark.parametrize("mbi,ok", [("1EG4-TE5-MK73", True), ("1EG4TE5MK73", True),
                                     ("1EG4-TE5-MK7S", False), ("0EG4TE5MK73", False), ("1SG4TE5MK73", False)])
def test_medicare_member_id_must_be_an_mbi(mbi, ok):
    d = claim(payer="Medicare"); d["insured"]["member_id"] = mbi
    assert ("MBI_FORMAT" not in codes(run(d))) is ok


def test_payer_names_are_matched_case_insensitively_and_by_alias():
    for name in ("bluecross", "BCBS", "Blue Cross"):
        assert run(claim(payer=name)).payer_matched == "BlueCross"


def test_unknown_payer_warns_instead_of_silently_passing():
    r = run(claim(payer="Acme Health"))
    assert r.payer_matched is None
    assert "PAYER_UNKNOWN" in codes(r, "warning")


# --- diagnoses ---------------------------------------------------------------

def test_category_code_is_not_billable():
    [i] = at(run(claim(diagnosis_codes=["M17.1", "I10"])), "DX_NOT_BILLABLE")
    assert i.field == "diagnosis_codes[0]" and i.box == "21"


def test_made_up_diagnosis_is_invalid():
    assert "DX_INVALID" in codes(run(claim(diagnosis_codes=["M17.19", "I10"])))


def test_diagnosis_without_dot_or_lowercase_is_accepted():
    assert run(claim(diagnosis_codes=["m1711", "i10"])).ready_to_submit


def test_diagnosis_code_set_follows_the_fiscal_year():
    # Z00.00 is valid in both years; a garbage code is invalid in both.
    d = claim(diagnosis_codes=["M17.11", "Z00.00"])
    for line in d["lines"]:
        line["date_from"] = "2026-06-15"  # FY2026
    assert "DX_INVALID" not in codes(run(d))


def test_duplicate_and_unused_diagnoses():
    r = run(claim(diagnosis_codes=["M17.11", "I10", "M17.11", "E11.9"]))
    assert "DX_DUPLICATE" in codes(r)
    assert any(i.code == "DX_UNUSED" and i.field == "diagnosis_codes[3]" for i in r.issues)


# --- service lines -----------------------------------------------------------

def test_invalid_place_of_service():
    d = claim(); d["lines"][0]["place_of_service"] = "28"  # unassigned in the CMS list
    [i] = at(run(d), "POS_INVALID")
    assert i.field == "lines[0].place_of_service" and i.box == "24B"


@pytest.mark.parametrize("code,expected", [("ABCDE", "PROC_FORMAT"), ("9921", "PROC_FORMAT"), ("J0000", "HCPCS_INVALID")])
def test_bad_procedure_codes(code, expected):
    d = claim(); d["lines"][1]["procedure_code"] = code
    assert expected in codes(run(d))


def test_real_hcpcs_code_passes():
    d = claim(); d["lines"][1]["procedure_code"] = "J1100"
    assert "HCPCS_INVALID" not in codes(run(d))


def test_unknown_and_duplicate_modifiers():
    d = claim(); d["lines"][1]["modifiers"] = ["ZZ", "RT", "RT"]
    r = run(d)
    assert any(i.code == "MOD_INVALID" and i.field == "lines[1].modifiers[0]" for i in r.issues)
    assert "MOD_DUPLICATE" in codes(r)


def test_more_than_four_modifiers():
    d = claim(); d["lines"][1]["modifiers"] = ["RT", "59", "XS", "76", "77"]
    assert "MOD_TOO_MANY" in codes(run(d))


def test_pointer_to_missing_diagnosis():
    d = claim(); d["lines"][1]["diagnosis_pointers"] = ["D"]
    [i] = at(run(d), "PTR_DANGLING")
    assert i.field == "lines[1].diagnosis_pointers[0]" and i.line == 1 and i.box == "24E"


def test_numeric_pointers_are_accepted():
    d = claim(); d["lines"][0]["diagnosis_pointers"] = ["1", "2"]
    assert run(d).ready_to_submit


@pytest.mark.parametrize("field,value,expected", [
    ("units", 0, "UNITS_INVALID"), ("units", None, "UNITS_MISSING"),
    ("charge", 0, "CHARGE_ZERO"), ("charge", -5, "CHARGE_NEGATIVE"), ("charge", 10.555, "CHARGE_FORMAT"),
    ("date_from", "2099-01-01", "DOS_FUTURE"), ("date_from", "12/45/2026", "DOS_FORMAT"),
])
def test_line_value_checks(field, value, expected):
    d = claim(total_charge=None); d["lines"][0][field] = value
    assert expected in codes(run(d))


def test_total_charge_must_match_lines():
    [i] = at(run(claim(total_charge=999.0)), "TOTAL_MISMATCH")
    assert i.box == "28" and "$370.00" in i.fix


def test_more_than_six_lines_is_info_not_error():
    d = claim(total_charge=None)
    d["lines"] = [copy.deepcopy(CLEAN["lines"][1]) | {"procedure_code": "J1100"} for _ in range(7)]
    r = run(d)
    assert "LINES_PAPER_LIMIT" in codes(r, "info")


# --- payer rules ---------------------------------------------------------------

def test_missing_modifier_25_is_on_the_em_line_with_a_suggested_fix():
    d = claim(); d["lines"][0]["modifiers"] = []
    [i] = [x for x in run(d).issues if x.rule_id == "R001"]
    assert i.field == "lines[0].modifiers" and i.suggested_change == {"line": 0, "add_modifier": "25"}
    assert i.source and i.source.url


def test_modifier_25_on_the_wrong_line_does_not_pass():
    d = claim(); d["lines"][0]["modifiers"] = []; d["lines"][1]["modifiers"] = ["25"]
    assert any(i.rule_id == "R001" for i in run(d).issues)


def test_bcbs_distinct_procedure_needs_59_only_with_another_procedure():
    d = claim(total_charge=None)
    d["lines"].append({"date_from": "2026-12-01", "place_of_service": "11", "procedure_code": "96372",
                       "diagnosis_pointers": ["A"], "charge": 30, "units": 1})
    assert any(i.rule_id == "BCBS-001" for i in run(d).issues)
    assert not any(i.rule_id == "BCBS-001" for i in run(CLEAN).issues)


def test_bundled_pair_with_bypass_modifier():
    d = claim(total_charge=None)
    d["lines"].append({"date_from": "2026-12-01", "place_of_service": "11", "procedure_code": "20600",
                       "modifiers": ["59"], "diagnosis_pointers": ["A"], "charge": 100, "units": 1})
    assert not any(i.rule_id == "R004B" for i in run(d).issues)
    d["lines"][2]["modifiers"] = []
    assert any(i.rule_id == "R004B" for i in run(d).issues)


def test_prior_auth_cleared_by_box_23():
    d = claim(payer="Aetna", total_charge=None)
    d["lines"][1]["procedure_code"] = "70553"
    r = run(d)
    assert {i.rule_id for i in r.issues} >= {"R005", "AETNA-001"}
    assert all(i.field == "prior_auth_number" for i in r.issues if i.rule_id in ("R005", "AETNA-001"))
    d["prior_auth_number"] = "PA-12345"
    assert not {i.rule_id for i in run(d).issues} & {"R005", "AETNA-001"}


def test_bcbs_telehealth_needs_pos_02_and_modifier_95():
    d = claim(); d["lines"][0]["place_of_service"] = "10"
    r = run(d)
    fields = {i.field for i in r.issues if i.rule_id == "BCBS-003"}
    assert fields == {"lines[0].place_of_service", "lines[0].modifiers"}


def test_bcbs_therapy_visit_limit():
    d = claim(total_charge=None)
    d["lines"][1]["procedure_code"] = "97110"
    assert any(i.rule_id == "BCBS-002" and i.severity == "warning" for i in run(d).issues)
    d["therapy_visits_to_date"] = 6
    assert any(i.rule_id == "BCBS-002" and i.severity == "error" for i in run(d).issues)
    d["therapy_visits_to_date"] = 2
    assert not any(i.rule_id == "BCBS-002" for i in run(d).issues)


def test_medicare_ga_modifier_needs_abn():
    d = claim(payer="Medicare"); d["insured"]["member_id"] = "1EG4-TE5-MK73"
    d["lines"][1]["modifiers"] = ["GA"]
    assert any(i.rule_id == "MEDICARE-002" for i in run(d).issues)
    d["abn_on_file"] = True
    assert not any(i.rule_id == "MEDICARE-002" for i in run(d).issues)


def test_routine_exam_diagnosis_does_not_support_ekg():
    d = claim(diagnosis_codes=["Z00.00"], total_charge=None)
    d["lines"] = [{"date_from": "2026-12-01", "place_of_service": "11", "procedure_code": "93000",
                   "diagnosis_pointers": ["A"], "charge": 40, "units": 1}]
    [i] = [x for x in run(d).issues if x.rule_id == "R002"]
    assert i.field == "lines[0].diagnosis_pointers"


def test_results_are_deterministic():
    d = claim(diagnosis_codes=["M17.1"], payer="Medicare")
    assert run(d).model_dump() == run(d).model_dump()


def test_discontinued_hcpcs_code():
    d = claim(); d["lines"][1]["procedure_code"] = "A4397"  # discontinued 2021-12-31
    [i] = at(run(d), "HCPCS_INACTIVE")
    assert "discontinued on 2021-12-31" in i.message
    d["lines"][1]["date_from"] = "2021-06-01"
    assert "HCPCS_INACTIVE" not in codes(run(d))
