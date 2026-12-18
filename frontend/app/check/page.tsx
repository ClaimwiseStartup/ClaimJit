import type { Metadata } from "next";
import Link from "next/link";
import { Logo } from "../../components/Navigation";
import ClaimChecker from "../../components/ClaimChecker";

export const metadata: Metadata = {
  title: "Check a claim — Prevo",
  description:
    "Enter a CMS-1500 claim and check NPI, tax ID, member ID, ICD-10-CM, CPT/HCPCS, modifiers, place of service, units, charges, diagnosis pointers and payer rules before you submit.",
};

export default function CheckPage() {
  return (
    <main className="min-h-screen bg-[#F8FAFC]">
      <header className="border-b border-[#E2E8F0] bg-white/80 backdrop-blur">
        <div className="max-w-[1400px] mx-auto flex items-center justify-between px-6 lg:px-10 h-[64px]">
          <Link href="/" aria-label="Prevo home">
            <Logo />
          </Link>
          <Link href="/" className="text-[14px] text-[#475569] hover:text-[#0B1220]">
            ← Back to site
          </Link>
        </div>
      </header>
      <div className="max-w-[1400px] mx-auto px-6 lg:px-10 py-10">
        <p className="eyebrow text-[#0F766E]">Claim check · CMS-1500 / 837P</p>
        <h1 className="display text-[40px] sm:text-[56px] text-[#0B1220] mt-3">
          Catch it <span className="accent text-[#0F766E]">before</span> the payer does.
        </h1>
        <p className="mt-4 max-w-2xl text-[17px] leading-relaxed text-[#475569]">
          Fill in the claim the way it goes on the CMS-1500, pick the payer, and run the check. Every problem shows up next
          to the box it&rsquo;s in, with how to fix it and where the rule comes from.
        </p>
        <ClaimChecker />
      </div>
    </main>
  );
}
