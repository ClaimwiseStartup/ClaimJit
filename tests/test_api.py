import pytest
from fastapi.testclient import TestClient

import main
import parser as note_parser
from helpers import CLEAN, claim

client = TestClient(main.app, raise_server_exceptions=False)


def fake_parse(lines, icd):
    def _parse(note):
        return note_parser.ParsedNote(lines=[note_parser.ParsedLine(**ln) for ln in lines], icd10_codes=icd, reasoning="test")
    return _parse


def test_health_reports_code_sets():
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["note_parsing_enabled"] is True
    assert "FY2027" in body["code_sets"]["icd10cm"]


def test_payers_listed():
    assert set(client.get("/payers").json()["payers"]) >= {"BlueCross", "Medicare", "Aetna", "United"}


def test_validate_clean_claim():
    r = client.post("/validate", json=CLEAN)
    assert r.status_code == 200 and r.json()["ready_to_submit"] is True


def test_validate_returns_field_level_issues():
    d = claim(); d["billing_provider"]["npi"] = "1234567890"
    body = client.post("/validate", json=d).json()
    assert body["ready_to_submit"] is False
    issue = next(i for i in body["issues"] if i["code"] == "NPI_CHECK_DIGIT")
    assert issue["field"] == "billing_provider.npi" and issue["box"] == "33a" and issue["fix"]


def test_validate_accepts_an_empty_claim_and_explains_it():
    r = client.post("/validate", json={})
    assert r.status_code == 200 and r.json()["summary"]["errors"] >= 8


def test_cors_only_allows_configured_site():
    ok = client.options("/validate", headers={"Origin": "https://claim-jit.vercel.app", "Access-Control-Request-Method": "POST"})
    assert ok.headers.get("access-control-allow-origin") == "https://claim-jit.vercel.app"
    bad = client.options("/validate", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"})
    assert "access-control-allow-origin" not in bad.headers


def test_analyze_autofixes_modifier_25_on_the_em_line(monkeypatch):
    monkeypatch.setattr(main, "parse_clinical_note",
                        fake_parse([{"procedure_code": "99213"}, {"procedure_code": "20610"}], ["M17.11", "I10"]))
    body = client.post("/analyze", json={"note": "knee", "payer": "BlueCross", "date_of_service": "2026-12-01"}).json()
    assert body["corrected_claim"]["lines"][0]["modifiers"] == ["25"]
    assert body["corrected_claim"]["lines"][1]["modifiers"] == []
    assert body["auto_fixed"] == 1 and body["ready_to_submit"] is True


def test_analyze_leaves_prior_auth_for_a_person(monkeypatch):
    monkeypatch.setattr(main, "parse_clinical_note", fake_parse([{"procedure_code": "70553"}], ["G43.909"]))
    body = client.post("/analyze", json={"note": "mri", "payer": "Aetna", "date_of_service": "2026-12-01"}).json()
    assert body["ready_to_submit"] is False and body["auto_fixed"] == 0
    assert any(a["action"] == "Obtain Prior Authorization" for a in body["human_actions"])


def test_analyze_flags_invalid_ai_codes(monkeypatch):
    monkeypatch.setattr(main, "parse_clinical_note", fake_parse([{"procedure_code": "99213"}], ["M17.1"]))
    body = client.post("/analyze", json={"note": "x", "payer": "BlueCross", "date_of_service": "2026-12-01"}).json()
    assert body["ready_to_submit"] is False
    assert any(a["policy_id"] == "DX_NOT_BILLABLE" for a in body["human_actions"])


def test_analyze_ai_failure_is_a_clear_502(monkeypatch):
    def boom(note):
        raise note_parser.NoteParsingError("The AI returned codes in a format we couldn't read. Try again.")
    monkeypatch.setattr(main, "parse_clinical_note", boom)
    r = client.post("/analyze", json={"note": "x", "payer": "BlueCross"})
    assert r.status_code == 502 and "couldn't read" in r.json()["detail"]


def test_analyze_without_key_is_a_clear_503(monkeypatch):
    def off(note):
        raise note_parser.NoteParsingUnavailable("Note parsing is turned off on this server.")
    monkeypatch.setattr(main, "parse_clinical_note", off)
    r = client.post("/analyze", json={"note": "x", "payer": "BlueCross"})
    assert r.status_code == 503


def test_analyze_rejects_empty_note():
    assert client.post("/analyze", json={"note": "", "payer": "BlueCross"}).status_code == 422


def test_rate_limit_returns_429(monkeypatch):
    limiter = main.RateLimiter(2, 60, "claim check")
    monkeypatch.setattr(main, "validate_limit", limiter)
    codes = [client.post("/validate", json=CLEAN).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


@pytest.mark.parametrize("env,message", [
    ({"ANTHROPIC_API_KEY": ""}, "ANTHROPIC_API_KEY is not set"),
    ({"ANTHROPIC_API_KEY": "abc"}, "doesn't look like an Anthropic key"),
    ({"ALLOWED_ORIGINS": "*"}, "'*' is not allowed"),
    ({"RATE_LIMIT_ANALYZE_PER_HOUR": "lots"}, "must be a whole number"),
])
def test_startup_config_errors_are_clear(monkeypatch, env, message):
    import settings
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    with pytest.raises(settings.ConfigError, match=message):
        settings.load()


def test_parsing_can_be_switched_off_without_a_key(monkeypatch):
    import settings
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    monkeypatch.setenv("NOTE_PARSING_ENABLED", "false")
    assert settings.load().note_parsing_enabled is False
