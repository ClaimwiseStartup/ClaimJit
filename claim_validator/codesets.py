"""Official code sets, loaded once from data/codesets/ (built by scripts/build_codesets.py).

- ICD-10-CM billable codes from CDC/NCHS, one file per federal fiscal year
  (FY2027 covers dates of service 2026-10-01 to 2027-09-30).
- HCPCS Level II codes and modifiers from the CMS quarterly file.
- Place-of-service codes from CMS.
- CPT codes and descriptions are licensed by the AMA, so CPT is checked for
  format only. CPT modifiers are a short fixed list kept here.
"""
import gzip
import json
from dataclasses import dataclass, field
from datetime import date
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data" / "codesets"

ICD10CM_SOURCE = "https://ftp.cdc.gov/pub/Health_Statistics/NCHS/Publications/ICD10CM/"
HCPCS_SOURCE = "https://www.cms.gov/medicare/coding-billing/healthcare-common-procedure-system/quarterly-update"
HCPCS_RELEASE = "2026-10"

# CPT (Level I) modifier codes. Codes only: AMA descriptors are copyrighted.
CPT_MODIFIERS = {
    "22", "23", "24", "25", "26", "27", "32", "33", "47", "50", "51", "52", "53",
    "54", "55", "56", "57", "58", "59", "62", "63", "66", "73", "74", "76", "77",
    "78", "79", "80", "81", "82", "90", "91", "92", "93", "95", "96", "97", "99",
    "P1", "P2", "P3", "P4", "P5", "P6",
}


@dataclass
class IcdYear:
    fiscal_year: int
    codes: dict[str, str]
    prefixes: set[str] = field(default_factory=set)  # every non-billable ancestor of a billable code


@dataclass
class HcpcsEntry:
    kind: str
    description: str
    added: str
    terminated: str


def fiscal_year(d: date) -> int:
    """US federal fiscal year: October starts the next year's code set."""
    return d.year + 1 if d.month >= 10 else d.year


@lru_cache(maxsize=None)
def icd10cm(fy: int) -> IcdYear | None:
    path = DATA / f"icd10cm_{fy}.tsv.gz"
    if not path.exists():
        return None
    codes: dict[str, str] = {}
    with gzip.open(path, "rt", encoding="utf-8") as f:
        for line in f:
            code, _, desc = line.rstrip("\n").partition("\t")
            if code:
                codes[code] = desc
    prefixes = {c[:n] for c in codes for n in range(3, len(c))} - codes.keys()
    return IcdYear(fy, codes, prefixes)


def icd10cm_years() -> list[int]:
    return sorted(int(p.name[8:12]) for p in DATA.glob("icd10cm_*.tsv.gz"))


@lru_cache(maxsize=None)
def hcpcs() -> dict[str, HcpcsEntry]:
    out: dict[str, HcpcsEntry] = {}
    with gzip.open(DATA / f"hcpcs_{HCPCS_RELEASE}.tsv.gz", "rt", encoding="utf-8") as f:
        for line in f:
            code, kind, desc, added, term = (line.rstrip("\n").split("\t") + [""] * 5)[:5]
            out[f"{kind}:{code}"] = HcpcsEntry(kind, desc, added, term)
    return out


def hcpcs_code(code: str) -> HcpcsEntry | None:
    return hcpcs().get(f"code:{code}")


def hcpcs_modifier(mod: str) -> HcpcsEntry | None:
    return hcpcs().get(f"modifier:{mod}")


@lru_cache(maxsize=None)
def place_of_service() -> dict[str, str]:
    with open(DATA / "place_of_service.json", encoding="utf-8") as f:
        return json.load(f)["codes"]


def versions() -> dict[str, str]:
    years = icd10cm_years()
    return {
        "icd10cm": ", ".join(f"FY{y}" for y in years) or "none loaded",
        "hcpcs": HCPCS_RELEASE,
        "place_of_service": "CMS list retrieved 2026-12-18",
    }


def warm() -> None:
    """Load everything up front so the first request isn't slow and missing files fail at startup."""
    for y in icd10cm_years():
        icd10cm(y)
    hcpcs()
    place_of_service()
