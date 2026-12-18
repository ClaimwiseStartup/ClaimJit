// Shapes shared with the API (claim_validator/models.py) and the form's own state.

export type Severity = "error" | "warning" | "info";

export type Issue = {
  severity: Severity;
  code: string;
  field: string;
  line: number | null;
  box: string | null;
  message: string;
  fix: string;
  rule_id: string | null;
  carc: string | null;
  source: { name: string; url: string | null } | null;
  rule_verified: boolean | null;
  suggested_change: { line: number; add_modifier?: string } | null;
};

export type ValidationResult = {
  ready_to_submit: boolean;
  summary: { errors: number; warnings: number; info: number };
  issues: Issue[];
  payer_matched: string | null;
  code_sets: Record<string, string>;
};

// Form state keeps everything as strings so inputs stay controlled.
export type LineForm = {
  date_from: string;
  date_to: string;
  place_of_service: string;
  procedure_code: string;
  modifiers: [string, string, string, string];
  pointers: string;
  charge: string;
  units: string;
  rendering_npi: string;
};

export type ClaimForm = {
  payer: string;
  patient: { first_name: string; last_name: string; date_of_birth: string; sex: string };
  insured: { member_id: string; group_number: string };
  billing_provider: { name: string; npi: string; tax_id: string; tax_id_type: string };
  diagnosis_codes: string[]; // always 12 slots, A-L
  prior_auth_number: string;
  abn_on_file: boolean;
  therapy_visits_to_date: string;
  lines: LineForm[];
};

export const LETTERS = "ABCDEFGHIJKL".split("");

export const emptyLine = (date = ""): LineForm => ({
  date_from: date,
  date_to: "",
  place_of_service: "11",
  procedure_code: "",
  modifiers: ["", "", "", ""],
  pointers: "A",
  charge: "",
  units: "1",
  rendering_npi: "",
});

export const emptyClaim = (): ClaimForm => ({
  payer: "BlueCross",
  patient: { first_name: "", last_name: "", date_of_birth: "", sex: "" },
  insured: { member_id: "", group_number: "" },
  billing_provider: { name: "", npi: "", tax_id: "", tax_id_type: "EIN" },
  diagnosis_codes: Array(12).fill(""),
  prior_auth_number: "",
  abn_on_file: false,
  therapy_visits_to_date: "",
  lines: [emptyLine()],
});

const dx = (codes: string[]) => [...codes, ...Array(12 - codes.length).fill("")];

// Fictional, de-identified sample claims. Never real patients.
export const SAMPLE_WITH_ERRORS: ClaimForm = {
  payer: "BlueCross",
  patient: { first_name: "Jordan", last_name: "Sample", date_of_birth: "1971-08-09", sex: "F" },
  insured: { member_id: "XYZ90012345", group_number: "GRP-2201" },
  billing_provider: { name: "Riverside Family Practice", npi: "1234567890", tax_id: "12-345678", tax_id_type: "EIN" },
  diagnosis_codes: dx(["M17.1", "I10"]),
  prior_auth_number: "",
  abn_on_file: false,
  therapy_visits_to_date: "",
  lines: [
    { ...emptyLine("2026-12-01"), procedure_code: "99213", pointers: "AB", charge: "150.00" },
    { ...emptyLine("2026-12-01"), procedure_code: "20610", modifiers: ["ZZ", "", "", ""], pointers: "C", charge: "220.00", units: "0" },
  ],
};

export const SAMPLE_CLEAN: ClaimForm = {
  ...SAMPLE_WITH_ERRORS,
  billing_provider: { name: "Riverside Family Practice", npi: "1234567893", tax_id: "12-3456789", tax_id_type: "EIN" },
  diagnosis_codes: dx(["M17.11", "I10"]),
  lines: [
    { ...emptyLine("2026-12-01"), procedure_code: "99213", modifiers: ["25", "", "", ""], pointers: "AB", charge: "150.00" },
    { ...emptyLine("2026-12-01"), procedure_code: "20610", modifiers: ["RT", "", "", ""], pointers: "A", charge: "220.00" },
  ],
};

const num = (s: string) => (s.trim() === "" || isNaN(Number(s)) ? null : Number(s));
const opt = (s: string) => (s.trim() === "" ? null : s.trim());

export function splitPointers(s: string): string[] {
  const t = s.trim().toUpperCase();
  if (!t) return [];
  return /[\s,]/.test(t) ? t.split(/[\s,]+/).filter(Boolean) : t.split("");
}

// Convert form strings into the API's claim shape. Trailing empty diagnosis slots are dropped.
export function toPayload(f: ClaimForm) {
  const dxList = [...f.diagnosis_codes];
  while (dxList.length && !dxList[dxList.length - 1].trim()) dxList.pop();
  return {
    payer: opt(f.payer),
    patient: {
      first_name: opt(f.patient.first_name),
      last_name: opt(f.patient.last_name),
      date_of_birth: opt(f.patient.date_of_birth),
      sex: opt(f.patient.sex),
    },
    insured: { member_id: opt(f.insured.member_id), group_number: opt(f.insured.group_number) },
    billing_provider: {
      name: opt(f.billing_provider.name),
      npi: opt(f.billing_provider.npi),
      tax_id: opt(f.billing_provider.tax_id),
      tax_id_type: opt(f.billing_provider.tax_id_type),
    },
    diagnosis_codes: dxList.map((d) => d.trim()),
    prior_auth_number: opt(f.prior_auth_number),
    abn_on_file: f.abn_on_file,
    therapy_visits_to_date: num(f.therapy_visits_to_date),
    lines: f.lines.map((l) => ({
      date_from: opt(l.date_from),
      date_to: opt(l.date_to),
      place_of_service: opt(l.place_of_service),
      procedure_code: opt(l.procedure_code),
      modifiers: l.modifiers.map((m) => m.trim().replace(/^-/, "")).filter(Boolean),
      diagnosis_pointers: splitPointers(l.pointers),
      charge: num(l.charge),
      units: num(l.units),
      rendering_npi: opt(l.rendering_npi),
    })),
  };
}

// Load a claim saved as JSON (the same shape the API takes) into the form.
export function fromPayload(raw: unknown): ClaimForm {
  const c = (raw ?? {}) as Record<string, any>; // eslint-disable-line @typescript-eslint/no-explicit-any
  const s = (v: unknown) => (v === null || v === undefined ? "" : String(v));
  const lines: LineForm[] = Array.isArray(c.lines) && c.lines.length
    ? c.lines.map((l: Record<string, unknown>) => {
        const mods = Array.isArray(l.modifiers) ? l.modifiers.map(s) : [];
        return {
          date_from: s(l.date_from),
          date_to: s(l.date_to),
          place_of_service: s(l.place_of_service),
          procedure_code: s(l.procedure_code),
          modifiers: [mods[0] ?? "", mods[1] ?? "", mods[2] ?? "", mods[3] ?? ""] as LineForm["modifiers"],
          pointers: Array.isArray(l.diagnosis_pointers) ? l.diagnosis_pointers.map(s).join("") : "",
          charge: s(l.charge),
          units: s(l.units),
          rendering_npi: s(l.rendering_npi),
        };
      })
    : [emptyLine()];
  return {
    payer: s(c.payer),
    patient: {
      first_name: s(c.patient?.first_name),
      last_name: s(c.patient?.last_name),
      date_of_birth: s(c.patient?.date_of_birth),
      sex: s(c.patient?.sex),
    },
    insured: { member_id: s(c.insured?.member_id), group_number: s(c.insured?.group_number) },
    billing_provider: {
      name: s(c.billing_provider?.name),
      npi: s(c.billing_provider?.npi),
      tax_id: s(c.billing_provider?.tax_id),
      tax_id_type: s(c.billing_provider?.tax_id_type) || "EIN",
    },
    diagnosis_codes: dx((Array.isArray(c.diagnosis_codes) ? c.diagnosis_codes.map(s) : []).slice(0, 12)),
    prior_auth_number: s(c.prior_auth_number),
    abn_on_file: Boolean(c.abn_on_file),
    therapy_visits_to_date: s(c.therapy_visits_to_date),
    lines,
  };
}
