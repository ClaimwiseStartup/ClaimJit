"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import { API_URL, UNREACHABLE, errorMessage } from "../lib/api";
import {
  LETTERS,
  SAMPLE_CLEAN,
  SAMPLE_WITH_ERRORS,
  emptyClaim,
  emptyLine,
  fromPayload,
  toPayload,
  type ClaimForm,
  type Issue,
  type LineForm,
  type Severity,
  type ValidationResult,
} from "../lib/claim";

const FALLBACK_PAYERS = ["BlueCross", "Medicare", "United", "Aetna"];

const SEV_STYLE: Record<Severity, { text: string; ring: string; bg: string; label: string }> = {
  error: { text: "text-[#991B1B]", ring: "border-[#DC2626] ring-1 ring-[#DC2626]/30", bg: "bg-[#FEF2F2]", label: "Error" },
  warning: { text: "text-[#B45309]", ring: "border-[#D97706] ring-1 ring-[#D97706]/30", bg: "bg-[#FFFBEB]", label: "Warning" },
  info: { text: "text-[#1E40AF]", ring: "border-[#3B82F6]", bg: "bg-[#EFF6FF]", label: "Note" },
};

const RANK: Record<Severity, number> = { error: 0, warning: 1, info: 2 };

function matches(issue: Issue, path: string) {
  return issue.field === path || issue.field.startsWith(path + "[") || issue.field.startsWith(path + ".");
}

function worst(issues: Issue[]): Severity | null {
  return issues.reduce<Severity | null>((w, i) => (w === null || RANK[i.severity] < RANK[w] ? i.severity : w), null);
}

// Move focus to the input an issue points at (tries the exact path, then its parents).
function focusField(path: string) {
  let p = path;
  while (p) {
    const el = document.querySelector<HTMLElement>(`[data-field="${p}"]`);
    if (el) {
      el.scrollIntoView({ behavior: "smooth", block: "center" });
      el.focus({ preventScroll: true });
      return;
    }
    const cut = Math.max(p.lastIndexOf("["), p.lastIndexOf("."));
    p = cut > 0 ? p.slice(0, cut) : "";
  }
}

const inputBase =
  "w-full rounded-lg border bg-white px-3 py-2 text-[14px] text-[#0B1220] placeholder:text-[#94A3B8] focus:outline-none focus:border-[#0F766E] focus:ring-1 focus:ring-[#0F766E]/30";

function Messages({ issues }: { issues: Issue[] }) {
  if (!issues.length) return null;
  return (
    <ul className="mt-1.5 space-y-1">
      {issues.map((i, k) => (
        <li key={k} className={`text-[12.5px] leading-snug ${SEV_STYLE[i.severity].text}`}>
          {i.message} <span className="text-[#475569]">{i.fix}</span>
        </li>
      ))}
    </ul>
  );
}

function Field({
  box,
  label,
  path,
  issues,
  children,
  className = "",
}: {
  box?: string;
  label: string;
  path: string;
  issues: Issue[];
  children: (props: { "data-field": string; className: string; "aria-invalid": boolean; id: string }) => ReactNode;
  className?: string;
}) {
  const mine = issues.filter((i) => matches(i, path));
  const sev = worst(mine);
  const id = `f-${path.replace(/[^a-z0-9]/gi, "-")}`;
  return (
    <div className={className}>
      <label htmlFor={id} className="block text-[11px] uppercase tracking-[0.06em] text-[#64748B] mb-1">
        {box && <b className="text-[#C2362F] mr-1">{box}.</b>}
        {label}
      </label>
      {children({
        "data-field": path,
        id,
        "aria-invalid": sev === "error",
        className: `${inputBase} ${sev ? SEV_STYLE[sev].ring : "border-[#CBD5E1]"}`,
      })}
      <Messages issues={mine} />
    </div>
  );
}

function Section({ title, box, children }: { title: string; box?: string; children: ReactNode }) {
  return (
    <section className="rounded-2xl border border-[#E2E8F0] bg-white p-5 sm:p-6">
      <h2 className="text-[13px] font-semibold uppercase tracking-[0.08em] text-[#0B1220] mb-4">
        {box && <span className="text-[#C2362F] mr-1.5">Box {box}</span>}
        {title}
      </h2>
      {children}
    </section>
  );
}

export default function ClaimChecker() {
  const [form, setForm] = useState<ClaimForm>(SAMPLE_WITH_ERRORS);
  const [payers, setPayers] = useState<string[]>(FALLBACK_PAYERS);
  const [result, setResult] = useState<ValidationResult | null>(null);
  const [checkedForm, setCheckedForm] = useState<ClaimForm | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const fileRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    fetch(`${API_URL}/payers`)
      .then((r) => (r.ok ? r.json() : null))
      .then((b) => b?.payers?.length && setPayers(b.payers))
      .catch(() => {});
  }, []);

  const issues = result?.issues ?? [];
  const stale = result !== null && checkedForm !== form;

  const set = (fn: (f: ClaimForm) => ClaimForm) => setForm((f) => fn(structuredClone(f)));
  const setLine = (i: number, patch: Partial<LineForm>) =>
    set((f) => {
      f.lines[i] = { ...f.lines[i], ...patch };
      return f;
    });

  const check = async (f: ClaimForm = form) => {
    setLoading(true);
    setError("");
    try {
      const res = await fetch(`${API_URL}/validate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(toPayload(f)),
      });
      if (!res.ok) throw new Error(await errorMessage(res));
      setResult(await res.json());
      setCheckedForm(f);
    } catch (e) {
      setError(e instanceof TypeError ? UNREACHABLE : e instanceof Error ? e.message : "Something went wrong.");
    } finally {
      setLoading(false);
    }
  };

  const applyFix = (issue: Issue) => {
    const ch = issue.suggested_change;
    if (!ch?.add_modifier) return;
    const next = structuredClone(form);
    const mods = next.lines[ch.line].modifiers;
    const slot = mods.findIndex((m) => !m.trim());
    if (slot === -1 || mods.includes(ch.add_modifier)) return;
    mods[slot] = ch.add_modifier;
    setForm(next);
    check(next);
  };

  const load = (f: ClaimForm) => {
    setForm(structuredClone(f));
    setResult(null);
    setCheckedForm(null);
    setError("");
  };

  const importJson = async (file: File) => {
    try {
      load(fromPayload(JSON.parse(await file.text())));
    } catch {
      setError("That file isn't valid JSON. Export a claim with “Download JSON” to see the expected format.");
    }
  };

  const downloadJson = () => {
    const blob = new Blob([JSON.stringify(toPayload(form), null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = "claim.json";
    a.click();
    URL.revokeObjectURL(a.href);
  };

  const total = form.lines.reduce((s, l) => s + (Number(l.charge) || 0), 0);
  const claimLevel = issues.filter((i) => i.line === null);
  const isMedicare = (result?.payer_matched ?? form.payer).toLowerCase().includes("medicare");

  return (
    <div className="mt-8 grid lg:grid-cols-12 gap-6 items-start">
      <div className="lg:col-span-8 space-y-5">
        <div className="rounded-xl border border-[#FDE68A] bg-[#FFFBEB] px-4 py-3 text-[13.5px] text-[#92400E]">
          <b>Preview: don&rsquo;t enter real patient information.</b>{" "}
          This early version isn&rsquo;t set up for protected health
          information yet. The sample claims below are fictional.
        </div>

        <div className="flex flex-wrap gap-2">
          <button onClick={() => load(SAMPLE_WITH_ERRORS)} className="px-3.5 py-2 rounded-full border border-[#CBD5E1] bg-white text-[13px] hover:border-[#0F766E]">
            Sample with errors
          </button>
          <button onClick={() => load(SAMPLE_CLEAN)} className="px-3.5 py-2 rounded-full border border-[#CBD5E1] bg-white text-[13px] hover:border-[#0F766E]">
            Clean sample
          </button>
          <button onClick={() => load(emptyClaim())} className="px-3.5 py-2 rounded-full border border-[#CBD5E1] bg-white text-[13px] hover:border-[#0F766E]">
            Blank claim
          </button>
          <button onClick={() => fileRef.current?.click()} className="px-3.5 py-2 rounded-full border border-[#CBD5E1] bg-white text-[13px] hover:border-[#0F766E]">
            Upload JSON
          </button>
          <button onClick={downloadJson} className="px-3.5 py-2 rounded-full border border-[#CBD5E1] bg-white text-[13px] hover:border-[#0F766E]">
            Download JSON
          </button>
          <input
            ref={fileRef}
            type="file"
            accept="application/json,.json"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0];
              if (file) importJson(file);
              e.target.value = "";
            }}
          />
        </div>

        <Section title="Payer">
          <Field label="Insurance company" path="payer" issues={issues} className="max-w-sm">
            {(p) => (
              <>
                <input {...p} list="payer-list" value={form.payer} onChange={(e) => set((f) => ({ ...f, payer: e.target.value }))} />
                <datalist id="payer-list">
                  {payers.map((n) => (
                    <option key={n} value={n} />
                  ))}
                </datalist>
              </>
            )}
          </Field>
        </Section>

        <Section title="Patient and insured">
          <div className="grid sm:grid-cols-2 gap-4">
            <Field box="1a" label="Insured's member ID" path="insured.member_id" issues={issues}>
              {(p) => <input {...p} value={form.insured.member_id} onChange={(e) => set((f) => ({ ...f, insured: { ...f.insured, member_id: e.target.value } }))} />}
            </Field>
            <Field box="11" label="Group number (optional)" path="insured.group_number" issues={issues}>
              {(p) => <input {...p} value={form.insured.group_number} onChange={(e) => set((f) => ({ ...f, insured: { ...f.insured, group_number: e.target.value } }))} />}
            </Field>
            <Field box="2" label="Patient last name" path="patient.last_name" issues={issues}>
              {(p) => <input {...p} value={form.patient.last_name} onChange={(e) => set((f) => ({ ...f, patient: { ...f.patient, last_name: e.target.value } }))} />}
            </Field>
            <Field box="2" label="Patient first name" path="patient.first_name" issues={issues}>
              {(p) => <input {...p} value={form.patient.first_name} onChange={(e) => set((f) => ({ ...f, patient: { ...f.patient, first_name: e.target.value } }))} />}
            </Field>
            <Field box="3" label="Date of birth" path="patient.date_of_birth" issues={issues}>
              {(p) => <input {...p} type="date" value={form.patient.date_of_birth} onChange={(e) => set((f) => ({ ...f, patient: { ...f.patient, date_of_birth: e.target.value } }))} />}
            </Field>
            <Field box="3" label="Sex" path="patient.sex" issues={issues}>
              {(p) => (
                <select {...p} value={form.patient.sex} onChange={(e) => set((f) => ({ ...f, patient: { ...f.patient, sex: e.target.value } }))}>
                  <option value="">Select…</option>
                  <option value="F">F</option>
                  <option value="M">M</option>
                  <option value="U">U (unknown)</option>
                </select>
              )}
            </Field>
          </div>
        </Section>

        <Section title="Billing provider">
          <div className="grid sm:grid-cols-2 gap-4">
            <Field box="33" label="Practice name" path="billing_provider.name" issues={issues}>
              {(p) => <input {...p} value={form.billing_provider.name} onChange={(e) => set((f) => ({ ...f, billing_provider: { ...f.billing_provider, name: e.target.value } }))} />}
            </Field>
            <Field box="33a" label="Billing NPI" path="billing_provider.npi" issues={issues}>
              {(p) => <input {...p} inputMode="numeric" value={form.billing_provider.npi} onChange={(e) => set((f) => ({ ...f, billing_provider: { ...f.billing_provider, npi: e.target.value } }))} />}
            </Field>
            <Field box="25" label="Federal tax ID" path="billing_provider.tax_id" issues={issues}>
              {(p) => <input {...p} value={form.billing_provider.tax_id} onChange={(e) => set((f) => ({ ...f, billing_provider: { ...f.billing_provider, tax_id: e.target.value } }))} />}
            </Field>
            <Field box="25" label="Tax ID type" path="billing_provider.tax_id_type" issues={issues}>
              {(p) => (
                <select {...p} value={form.billing_provider.tax_id_type} onChange={(e) => set((f) => ({ ...f, billing_provider: { ...f.billing_provider, tax_id_type: e.target.value } }))}>
                  <option value="EIN">EIN</option>
                  <option value="SSN">SSN</option>
                </select>
              )}
            </Field>
          </div>
        </Section>

        <Section title="Diagnoses (ICD-10-CM)" box="21">
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {LETTERS.map((letter, i) => (
              <Field key={letter} label={`${letter}`} path={`diagnosis_codes[${i}]`} issues={issues}>
                {(p) => (
                  <input
                    {...p}
                    className={`${p.className} font-mono uppercase`}
                    placeholder={i < 2 ? (i === 0 ? "M17.11" : "I10") : ""}
                    value={form.diagnosis_codes[i]}
                    onChange={(e) =>
                      set((f) => {
                        f.diagnosis_codes[i] = e.target.value;
                        return f;
                      })
                    }
                  />
                )}
              </Field>
            ))}
          </div>
          <Messages issues={issues.filter((i) => i.field === "diagnosis_codes")} />
        </Section>

        <Section title="Service lines" box="24">
          <div className="space-y-4">
            {form.lines.map((line, li) => {
              const lp = `lines[${li}]`;
              const lineIssues = issues.filter((i) => i.line === li);
              const cell = (path: string) => {
                const sev = worst(lineIssues.filter((i) => matches(i, `${lp}.${path}`)));
                return `${inputBase} px-2 ${sev ? SEV_STYLE[sev].ring : "border-[#CBD5E1]"}`;
              };
              return (
                <div key={li} className="rounded-xl border border-[#E2E8F0] p-3 sm:p-4">
                  <div className="flex items-center justify-between mb-2">
                    <p className="text-[12px] font-semibold text-[#0B1220]">Line {li + 1}</p>
                    {form.lines.length > 1 && (
                      <button
                        onClick={() =>
                          set((f) => {
                            f.lines.splice(li, 1);
                            return f;
                          })
                        }
                        className="text-[12px] text-[#64748B] hover:text-[#991B1B]"
                      >
                        Remove
                      </button>
                    )}
                  </div>
                  <div className="grid grid-cols-2 sm:grid-cols-6 lg:grid-cols-12 gap-2 text-[11px] text-[#64748B]">
                    <label className="col-span-2 lg:col-span-2">
                      <b className="text-[#C2362F]">24A.</b> Date of service
                      <input data-field={`${lp}.date_from`} type="date" className={cell("date_from")} value={line.date_from} onChange={(e) => setLine(li, { date_from: e.target.value })} />
                    </label>
                    <label className="col-span-1 lg:col-span-1">
                      <b className="text-[#C2362F]">24B.</b> POS
                      <input data-field={`${lp}.place_of_service`} className={`${cell("place_of_service")} font-mono`} value={line.place_of_service} onChange={(e) => setLine(li, { place_of_service: e.target.value })} />
                    </label>
                    <label className="col-span-1 lg:col-span-2">
                      <b className="text-[#C2362F]">24D.</b> CPT/HCPCS
                      <input data-field={`${lp}.procedure_code`} className={`${cell("procedure_code")} font-mono uppercase`} value={line.procedure_code} onChange={(e) => setLine(li, { procedure_code: e.target.value })} />
                    </label>
                    <div className="col-span-2 lg:col-span-3">
                      <b className="text-[#C2362F]">24D.</b> Modifiers
                      <div className="grid grid-cols-4 gap-1">
                        {line.modifiers.map((m, mi) => (
                          <input
                            key={mi}
                            aria-label={`Line ${li + 1} modifier ${mi + 1}`}
                            data-field={mi === 0 ? `${lp}.modifiers` : `${lp}.modifiers[${mi}]`}
                            className={`${cell(`modifiers[${mi}]`)} font-mono uppercase text-center ${
                              mi === 0 && worst(lineIssues.filter((i) => i.field === `${lp}.modifiers`)) ? SEV_STYLE.error.ring : ""
                            }`}
                            maxLength={3}
                            value={m}
                            onChange={(e) => {
                              const mods = [...line.modifiers] as LineForm["modifiers"];
                              mods[mi] = e.target.value;
                              setLine(li, { modifiers: mods });
                            }}
                          />
                        ))}
                      </div>
                    </div>
                    <label className="col-span-1 lg:col-span-1">
                      <b className="text-[#C2362F]">24E.</b> Dx ptr
                      <input data-field={`${lp}.diagnosis_pointers`} className={`${cell("diagnosis_pointers")} font-mono uppercase`} placeholder="AB" value={line.pointers} onChange={(e) => setLine(li, { pointers: e.target.value })} />
                    </label>
                    <label className="col-span-1 lg:col-span-2">
                      <b className="text-[#C2362F]">24F.</b> Charge $
                      <input data-field={`${lp}.charge`} inputMode="decimal" className={cell("charge")} value={line.charge} onChange={(e) => setLine(li, { charge: e.target.value })} />
                    </label>
                    <label className="col-span-1 lg:col-span-1">
                      <b className="text-[#C2362F]">24G.</b> Units
                      <input data-field={`${lp}.units`} inputMode="decimal" className={cell("units")} value={line.units} onChange={(e) => setLine(li, { units: e.target.value })} />
                    </label>
                    <label className="col-span-2 sm:col-span-3 lg:col-span-3">
                      <b className="text-[#C2362F]">24J.</b> Rendering NPI (optional)
                      <input data-field={`${lp}.rendering_npi`} inputMode="numeric" className={cell("rendering_npi")} value={line.rendering_npi} onChange={(e) => setLine(li, { rendering_npi: e.target.value })} />
                    </label>
                  </div>
                  <Messages issues={lineIssues} />
                </div>
              );
            })}
          </div>
          <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
            <button
              onClick={() =>
                set((f) => {
                  f.lines.push(emptyLine(f.lines[f.lines.length - 1]?.date_from ?? ""));
                  return f;
                })
              }
              className="px-3.5 py-2 rounded-full border border-dashed border-[#94A3B8] text-[13px] hover:border-[#0F766E]"
            >
              + Add line
            </button>
            <p className="text-[13px] text-[#475569]">
              <b className="text-[#C2362F]">28.</b> Total charge <span className="font-mono text-[#0B1220]">${total.toFixed(2)}</span>
            </p>
          </div>
        </Section>

        <Section title="Authorization and payer details">
          <div className="grid sm:grid-cols-2 gap-4">
            <Field box="23" label="Prior authorization number" path="prior_auth_number" issues={issues}>
              {(p) => <input {...p} value={form.prior_auth_number} onChange={(e) => set((f) => ({ ...f, prior_auth_number: e.target.value }))} />}
            </Field>
            <Field label="Therapy visits so far this year (if billing therapy)" path="therapy_visits_to_date" issues={issues}>
              {(p) => <input {...p} inputMode="numeric" value={form.therapy_visits_to_date} onChange={(e) => set((f) => ({ ...f, therapy_visits_to_date: e.target.value }))} />}
            </Field>
            {isMedicare && (
              <label className="flex items-center gap-2 text-[14px] text-[#0B1220] sm:col-span-2">
                <input type="checkbox" checked={form.abn_on_file} onChange={(e) => set((f) => ({ ...f, abn_on_file: e.target.checked }))} />
                Patient signed an Advance Beneficiary Notice (ABN)
              </label>
            )}
          </div>
        </Section>
      </div>

      <aside className="order-first lg:order-last lg:col-span-4 lg:sticky lg:top-6 space-y-4">
        <button
          onClick={() => check()}
          disabled={loading}
          className="w-full px-5 py-3.5 rounded-full bg-[#0B1220] text-white text-[15px] font-medium hover:bg-[#1E293B] disabled:opacity-60"
        >
          {loading ? "Checking…" : result ? "Check again" : "Check claim"}
        </button>

        {error && <div className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-[13.5px] text-[#991B1B]">{error}</div>}

        {result && (
          <div className="rounded-2xl border border-[#E2E8F0] bg-white overflow-hidden" aria-live="polite">
            <div className={`px-5 py-4 ${result.ready_to_submit ? "bg-[#F0FDFA]" : "bg-[#FEF2F2]"}`}>
              <p className={`text-[17px] font-semibold ${result.ready_to_submit ? "text-[#0F766E]" : "text-[#991B1B]"}`}>
                {result.ready_to_submit ? "Ready to submit" : `${result.summary.errors} problem${result.summary.errors === 1 ? "" : "s"} to fix`}
              </p>
              <p className="text-[12.5px] text-[#475569] mt-0.5">
                {result.summary.warnings} warning{result.summary.warnings === 1 ? "" : "s"} · {result.summary.info} note
                {result.summary.info === 1 ? "" : "s"}
                {result.payer_matched ? ` · ${result.payer_matched} rules applied` : " · general rules only"}
              </p>
              {stale && <p className="text-[12px] text-[#B45309] mt-1">You&rsquo;ve edited the claim since this check. Check again to update.</p>}
            </div>
            <ol className="divide-y divide-[#F1F5F9] max-h-[60vh] overflow-y-auto">
              {[...claimLevel, ...issues.filter((i) => i.line !== null)].map((i, k) => (
                <li key={k} className={`px-5 py-3 ${SEV_STYLE[i.severity].bg}/40`}>
                  <button onClick={() => focusField(i.field)} className="text-left w-full">
                    <p className="text-[11px] uppercase tracking-[0.06em]">
                      <span className={`font-semibold ${SEV_STYLE[i.severity].text}`}>{SEV_STYLE[i.severity].label}</span>
                      <span className="text-[#94A3B8]">
                        {i.box ? ` · Box ${i.box}` : ""}
                        {i.line !== null ? ` · Line ${i.line + 1}` : ""}
                        {i.rule_id ? ` · ${i.rule_id}` : ""}
                      </span>
                    </p>
                    <p className="text-[13.5px] text-[#0B1220] mt-0.5">{i.message}</p>
                    <p className="text-[12.5px] text-[#475569] mt-0.5">{i.fix}</p>
                  </button>
                  <div className="mt-1.5 flex flex-wrap items-center gap-3 text-[11.5px]">
                    {i.suggested_change?.add_modifier && (
                      <button onClick={() => applyFix(i)} className="px-2.5 py-1 rounded-full bg-[#0F766E] text-white hover:bg-[#115E59]">
                        Add modifier {i.suggested_change.add_modifier}
                      </button>
                    )}
                    {i.source &&
                      (i.source.url ? (
                        <a href={i.source.url} target="_blank" rel="noopener noreferrer" className="text-[#0F766E] underline underline-offset-2">
                          Source: {i.source.name}
                        </a>
                      ) : (
                        <span className="text-[#94A3B8]">Source: {i.source.name}</span>
                      ))}
                  </div>
                </li>
              ))}
              {issues.length === 0 && <li className="px-5 py-4 text-[13.5px] text-[#475569]">No problems found.</li>}
            </ol>
            <p className="px-5 py-3 border-t border-[#F1F5F9] text-[11px] text-[#94A3B8]">
              Code sets: ICD-10-CM {result.code_sets.icd10cm} · HCPCS {result.code_sets.hcpcs}. CPT codes are checked for format only.
            </p>
          </div>
        )}
      </aside>
    </div>
  );
}
