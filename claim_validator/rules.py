"""Payer rules engine.

Rules live in data/payer_rules.json as data, not code. Each rule names a `kind`, and
each kind has one evaluator below. Adding a payer or a rule of an existing kind is a
data change only. Evaluation is deterministic: same claim + same rules = same issues,
in the same order.
"""
import json
from dataclasses import dataclass
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Callable

from .fields import normalize_icd, pointer_index, procedure_kind
from .models import Claim, Issue, RuleSource

RULES_PATH = Path(__file__).resolve().parent.parent / "data" / "payer_rules.json"

EM_PREFIXES = ("992", "993", "994")  # E/M visit code ranges used to tell visits from procedures


@lru_cache(maxsize=None)
def load() -> dict:
    with open(RULES_PATH, encoding="utf-8") as f:
        data = json.load(f)
    unknown = {r["kind"] for r in data["rules"]} - EVALUATORS.keys()
    if unknown:
        raise ValueError(f"{RULES_PATH.name} uses rule kinds the engine can't run: {sorted(unknown)}")
    return data


def payer_names() -> list[str]:
    return list(load()["payers"].keys())


def resolve_payer(name: str | None) -> tuple[str | None, dict | None]:
    if not name or not name.strip():
        return None, None
    key = name.strip().lower()
    for canonical, info in load()["payers"].items():
        if key == canonical.lower() or key == info["id"].lower() or key in info.get("aliases", []):
            return canonical, info
    return None, None


@dataclass
class Line:
    index: int
    code: str
    modifiers: set[str]
    dos: date | None
    pos: str
    dx: list[str]  # diagnosis codes this line points to, in pointer order


def _in_effect(rule: dict, d: date | None) -> bool:
    if d is None:
        return True
    start, end = rule.get("effective_start"), rule.get("effective_end")
    return (not start or d >= date.fromisoformat(start)) and (not end or d <= date.fromisoformat(end))


def _issue(rule: dict, line: Line | None, message: str, field: str | None = None, box: str = "24D",
           add_modifier: str | None = None) -> Issue:
    src = rule.get("source")
    return Issue(
        severity=rule["severity"],
        code=f"RULE_{rule['kind'].upper()}",
        field=field or (f"lines[{line.index}].procedure_code" if line else "lines"),
        line=line.index if line else None,
        box=box,
        message=message,
        fix=rule["fix"],
        rule_id=rule["id"],
        carc=rule.get("carc"),
        source=RuleSource(**src) if src else RuleSource(name="Prevo internal rule (not yet checked against a published policy)"),
        rule_verified=rule.get("verified", False),
        suggested_change={"line": line.index, "add_modifier": add_modifier} if line and add_modifier else None,
    )


def _same_day(lines: list[Line], a: Line) -> list[Line]:
    return [b for b in lines if b is not a and b.dos == a.dos]


def _modifier_on_pair(rule, lines, claim):
    out = []
    for a in lines:
        if a.code not in rule["codes"] or rule["modifier"] in a.modifiers:
            continue
        partner = next((b for b in _same_day(lines, a) if b.code in rule["with_codes"]), None)
        if partner:
            out.append(_issue(rule, a, f"Line {a.index + 1} ({a.code}) is billed the same day as {partner.code} "
                                       f"(line {partner.index + 1}) without modifier {rule['modifier']}.",
                              field=f"lines[{a.index}].modifiers", add_modifier=rule["modifier"]))
    return out


def _modifier_with_other_procedure(rule, lines, claim):
    out = []
    for a in lines:
        if a.code not in rule["codes"] or a.modifiers & set(rule["modifiers_any"]):
            continue
        other = next((b for b in _same_day(lines, a)
                      if b.code != a.code and not b.code.startswith(EM_PREFIXES) and procedure_kind(b.code) == "cpt"), None)
        if other:
            out.append(_issue(rule, a, f"Line {a.index + 1} ({a.code}) is billed with another procedure ({other.code}) "
                                       f"on the same day without {' or '.join(rule['modifiers_any'][:2])}.",
                              field=f"lines[{a.index}].modifiers", add_modifier=rule["modifiers_any"][0]))
    return out


def _dx_not_supporting(rule, lines, claim):
    out = []
    for a in lines:
        if a.code in rule["codes"] and a.dx and all(d.startswith(tuple(rule["icd_prefixes"])) for d in a.dx):
            out.append(_issue(rule, a, f"Line {a.index + 1} ({a.code}) only points to routine-exam diagnoses "
                                       f"({', '.join(a.dx)}), which don't show why it was needed.",
                              field=f"lines[{a.index}].diagnosis_pointers", box="24E"))
    return out


def _not_covered(rule, lines, claim):
    out = []
    for a in lines:
        if a.code not in rule["codes"]:
            continue
        if "GA" in a.modifiers and claim.abn_on_file:
            out.append(_issue({**rule, "severity": "info"}, a,
                              f"Line {a.index + 1} ({a.code}) isn't covered, but a signed ABN and modifier GA are on file, "
                              "so the patient can be billed."))
        else:
            out.append(_issue(rule, a, f"Line {a.index + 1} ({a.code}): {rule['title']}."))
    return out


def _prior_auth(rule, lines, claim):
    if claim.prior_auth_number and claim.prior_auth_number.strip():
        return []
    return [_issue(rule, a, f"Line {a.index + 1} ({a.code}) needs prior authorization, but box 23 is empty.",
                   field="prior_auth_number", box="23")
            for a in lines if a.code in rule["codes"]]


def _bundled_pair(rule, lines, claim):
    out = []
    bypass = set(rule.get("bypass_modifiers", []))
    for b in lines:
        if b.code not in rule["column2"] or (bypass and b.modifiers & bypass):
            continue
        a = next((x for x in _same_day(lines, b) if x.code in rule["column1"] and x.code != b.code), None)
        if a:
            out.append(_issue(rule, b, f"Line {b.index + 1} ({b.code}) is bundled into {a.code} (line {a.index + 1}) "
                                       "on the same day and won't be paid separately."))
    return out


def _visit_limit_auth(rule, lines, claim):
    hits = [a for a in lines if a.code in rule["codes"]]
    if not hits or (claim.prior_auth_number and claim.prior_auth_number.strip()):
        return []
    if claim.therapy_visits_to_date is None:
        return [_issue({**rule, "severity": "warning"}, hits[0],
                       f"This payer needs prior authorization after {rule['max_visits']} therapy visits, "
                       "and we don't know how many visits the patient has had this year.",
                       field="therapy_visits_to_date", box="23")]
    if claim.therapy_visits_to_date + 1 > rule["max_visits"]:
        return [_issue(rule, hits[0], f"This is therapy visit {claim.therapy_visits_to_date + 1}; visits after "
                                      f"{rule['max_visits']} need prior authorization in box 23.",
                       field="prior_auth_number", box="23")]
    return []


def _telehealth(rule, lines, claim):
    out = []
    for a in lines:
        if a.code not in rule["codes"]:
            continue
        tele = a.pos in rule["telehealth_pos"] or rule["required_modifier"] in a.modifiers
        if not tele:
            continue
        if a.pos != rule["required_pos"]:
            out.append(_issue(rule, a, f"Line {a.index + 1} is a telehealth visit but uses place of service {a.pos or 'blank'}.",
                              field=f"lines[{a.index}].place_of_service", box="24B"))
        if rule["required_modifier"] not in a.modifiers:
            out.append(_issue(rule, a, f"Line {a.index + 1} is a telehealth visit without modifier {rule['required_modifier']}.",
                              field=f"lines[{a.index}].modifiers", add_modifier=rule["required_modifier"]))
    return out


def _abn_modifier(rule, lines, claim):
    if claim.abn_on_file:
        return []
    return [_issue(rule, a, f"Line {a.index + 1} uses modifier {rule['modifier']} but no signed ABN is marked as on file.",
                   field=f"lines[{a.index}].modifiers")
            for a in lines if rule["modifier"] in a.modifiers]


EVALUATORS: dict[str, Callable[[dict, list[Line], Claim], list[Issue]]] = {
    "modifier_on_pair": _modifier_on_pair,
    "modifier_with_other_procedure": _modifier_with_other_procedure,
    "dx_not_supporting": _dx_not_supporting,
    "not_covered": _not_covered,
    "prior_auth": _prior_auth,
    "bundled_pair": _bundled_pair,
    "visit_limit_auth": _visit_limit_auth,
    "telehealth": _telehealth,
    "abn_modifier": _abn_modifier,
}


def build_lines(claim: Claim, dates: list[date | None]) -> list[Line]:
    out = []
    for i, ln in enumerate(claim.lines):
        dx = []
        for p in ln.diagnosis_pointers:
            idx = pointer_index(p)
            if idx is not None and idx < len(claim.diagnosis_codes):
                dx.append(normalize_icd(claim.diagnosis_codes[idx]))
        out.append(Line(
            index=i,
            code=(ln.procedure_code or "").strip().upper(),
            modifiers={m.strip().upper() for m in ln.modifiers if m and m.strip()},
            dos=dates[i],
            pos=(ln.place_of_service or "").strip().zfill(2) if ln.place_of_service else "",
            dx=dx,
        ))
    return out


def evaluate(claim: Claim, payer: str | None, dates: list[date | None]) -> list[Issue]:
    lines = build_lines(claim, dates)
    claim_date = min((d for d in dates if d), default=None)
    out: list[Issue] = []
    for rule in load()["rules"]:
        if rule["payer"] != "*" and rule["payer"] != payer:
            continue
        if not _in_effect(rule, claim_date):
            continue
        out += EVALUATORS[rule["kind"]](rule, lines, claim)
    return out
