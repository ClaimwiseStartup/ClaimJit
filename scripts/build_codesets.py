"""Build the compact code-set files in data/codesets/ from official downloads.

Sources (download these first, then pass their paths):
  ICD-10-CM  CDC/NCHS  https://ftp.cdc.gov/pub/Health_Statistics/NCHS/Publications/ICD10CM/<FY>/
             file icd10cm-codes-<FY>.txt inside icd10cm-code-descriptions-<FY>.zip
  HCPCS II   CMS       https://www.cms.gov/medicare/coding-billing/healthcare-common-procedure-system/quarterly-update
             file HCPC<YYYY>_<MON>_ANWEB_<date>.txt inside the alpha-numeric HCPCS zip

Usage:
  python scripts/build_codesets.py icd10cm <FY> <path to icd10cm-codes-FY.txt>
  python scripts/build_codesets.py hcpcs <label e.g. 2026-10> <path to HCPC..._ANWEB_....txt>

Output is gzipped tab-separated text: code<TAB>description (ICD-10-CM),
code<TAB>kind<TAB>short description<TAB>added<TAB>terminated (HCPCS).
"""
import gzip
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "data" / "codesets"


def build_icd10cm(fy: str, src: str) -> None:
    rows = []
    with open(src, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line.strip():
                continue
            code, desc = line[:7].strip(), line[8:].strip()
            rows.append(f"{code}\t{desc}")
    out = OUT / f"icd10cm_{fy}.tsv.gz"
    with gzip.open(out, "wt", encoding="utf-8", compresslevel=9) as g:
        g.write("\n".join(rows) + "\n")
    print(f"{out.name}: {len(rows)} billable codes")


def build_hcpcs(label: str, src: str) -> None:
    # Fixed-width layout from HCPC<YYYY>_recordlayout.txt:
    # 1-5 code, 4-5 modifier, 11 record id (3 = procedure, 7 = modifier; first line only),
    # 92-119 short description, 269-276 added date, 285-292 termination date.
    rows = []
    with open(src, encoding="latin-1") as f:
        for line in f:
            rec = line[10:11]
            if rec == "3":
                kind, code = "code", line[0:5].strip()
            elif rec == "7":
                kind, code = "modifier", line[3:5].strip()
            else:
                continue
            short = line[91:119].strip()
            added = line[268:276].strip()
            term = line[284:292].strip()
            rows.append(f"{code}\t{kind}\t{short}\t{added}\t{term}")
    out = OUT / f"hcpcs_{label}.tsv.gz"
    with gzip.open(out, "wt", encoding="utf-8", compresslevel=9) as g:
        g.write("\n".join(rows) + "\n")
    print(f"{out.name}: {len(rows)} codes and modifiers")


if __name__ == "__main__":
    if len(sys.argv) != 4 or sys.argv[1] not in ("icd10cm", "hcpcs"):
        sys.exit(__doc__)
    OUT.mkdir(parents=True, exist_ok=True)
    (build_icd10cm if sys.argv[1] == "icd10cm" else build_hcpcs)(sys.argv[2], sys.argv[3])
