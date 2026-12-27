"use client";

import { useMemo, useState, type FormEvent } from "react";
import { useRouter } from "next/navigation";

import { ActionLink, RbiNotice, SurfaceCard, SurfaceTile } from "@/components/ui/primitives";
import { SignInPrompt } from "@/components/SignInPrompt";
import { apiFetch } from "@/lib/api";
import type { BorrowerSignalInput, ParseStatementResult } from "@/lib/scoring";
import { clearStatementData, saveIntakePayload, saveParsedStatementResult } from "@/lib/scoring";
import { useSignedIn } from "@/lib/use-signed-in";

type EmploymentTypeUi = "salaried" | "freelance" | "self_employed" | "gig_worker" | "business_owner";

function normalizeEmployment(type: EmploymentTypeUi): BorrowerSignalInput["employment"]["employment_type"] {
  if (type === "salaried") return "salaried";
  if (type === "freelance") return "freelance";
  return "self_employed";
}

export default function IntakePage() {
  const router = useRouter();
  const signedIn = useSignedIn();
  const [borrowerName, setBorrowerName] = useState("");
  const [employmentType, setEmploymentType] = useState<EmploymentTypeUi>("self_employed");
  const [gstApplicable, setGstApplicable] = useState(false);
  const [loanAmountRequested, setLoanAmountRequested] = useState(120000);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fileLabel = useMemo(() => {
    if (!selectedFile) return "No file selected";
    const sizeKb = Math.max(1, Math.round(selectedFile.size / 1024));
    return `${selectedFile.name} (${sizeKb} KB)`;
  }, [selectedFile]);

  const submitStatement = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    if (!borrowerName.trim()) {
      setError("Full name is required.");
      return;
    }
    if (!selectedFile) {
      setError("Please upload a PDF or CSV statement.");
      return;
    }
    if (selectedFile.size > 10 * 1024 * 1024) {
      setError("Please choose a statement smaller than 10 MB.");
      return;
    }
    if (!/\.(pdf|csv)$/i.test(selectedFile.name)) {
      setError("Please choose a PDF or CSV bank statement.");
      return;
    }

    setIsSubmitting(true);
    try {
      const formData = new FormData();
      formData.append("file", selectedFile);
      formData.append("borrower_name", borrowerName.trim());
      formData.append("employment_type", normalizeEmployment(employmentType));
      formData.append("gst_applicable", gstApplicable ? "true" : "false");
      formData.append("loan_amount_requested", String(Math.max(0, loanAmountRequested)));

      const parsed = await apiFetch<ParseStatementResult>("/parse/statement", {
        method: "POST",
        body: formData,
        timeoutMs: 30000
      });

      clearStatementData();
      const wasSaved = saveIntakePayload(parsed.borrower_signals);
      if (!wasSaved) {
        setError("Unable to cache parsed intake in this browser.");
        return;
      }
      saveParsedStatementResult(parsed);
      router.push("/ai-processing?source=intake");
    } catch (submitError) {
      const message = submitError instanceof Error ? submitError.message : "Unable to parse statement.";
      if (message.toLowerCase().includes("image-only")) {
        setError(
          "This PDF appears to be scanned/image-only. Please upload a text-based bank PDF export or CSV."
        );
      } else if (message.toLowerCase().includes("timed out")) {
        setError(
          "PDF parsing took too long. Please retry once, or upload the same statement as CSV for faster processing."
        );
      } else {
        setError(message);
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const useDemoStatement = () => {
    router.push("/ai-processing?persona=raju&source=demo");
  };

  return (
    <div className="space-y-6">
      <SurfaceCard>
        <span className="eyebrow">Upload-first intake</span>
        <h1 className="headline mt-4 text-4xl font-extrabold">Upload bank statement to start scoring</h1>
        <p className="mt-2 text-sm muted">Tell us a little about the borrower, then upload a recent statement. We only use transaction patterns needed for this assessment.</p>
      </SurfaceCard>

      {signedIn === false ? (
        <SignInPrompt
          title="Sign in to upload a statement"
          description="Statements hold financial details, so uploads need an account. You can explore the synthetic demos without one."
          nextPath="/intake"
        />
      ) : null}

      <form className="space-y-5" onSubmit={submitStatement} hidden={!signedIn}>
        <SurfaceTile>
          <h2 className="headline text-xl font-bold">Step 1 — Basic details</h2>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <label className="form-label">
              Full name
              <input
                className="form-input"
                value={borrowerName}
                onChange={(event) => setBorrowerName(event.target.value)}
                placeholder="e.g. Raju Kumar"
                required
              />
            </label>
            <label className="form-label">
              Employment type
              <select
                className="form-select"
                value={employmentType}
                onChange={(event) => setEmploymentType(event.target.value as EmploymentTypeUi)}
              >
                <option value="salaried">Salaried</option>
                <option value="freelance">Freelancer</option>
                <option value="self_employed">Self-employed</option>
                <option value="gig_worker">Gig worker</option>
                <option value="business_owner">Business owner</option>
              </select>
            </label>
            <label className="form-label">
              GST registered?
              <select
                className="form-select"
                value={gstApplicable ? "yes" : "no"}
                onChange={(event) => setGstApplicable(event.target.value === "yes")}
              >
                <option value="no">No</option>
                <option value="yes">Yes</option>
              </select>
            </label>
            <label className="form-label">
              Loan amount requested (INR)
              <input
                className="form-input"
                type="number"
                min={0}
                value={loanAmountRequested}
                onChange={(event) => setLoanAmountRequested(Number(event.target.value || 0))}
              />
            </label>
          </div>
        </SurfaceTile>

        <SurfaceTile>
          <h2 className="headline text-xl font-bold">Step 2 — Upload a statement</h2>
          <div className="mt-4 rounded-2xl border border-dashed border-outline-variant/50 bg-surface-low/80 p-5">
            <p className="text-sm font-semibold text-slate-100">Upload your bank statement (PDF or CSV)</p>
            <p className="mt-1 text-xs muted">PDF or CSV, up to 10 MB. SBI, HDFC, Axis, and ICICI formats are recognised; other banks use a safe generic parser.</p>
            <input
              className="mt-4 form-input"
              type="file"
              accept=".pdf,.csv,application/pdf,text/csv"
              onChange={(event) => setSelectedFile(event.target.files?.[0] ?? null)}
            />
            <p className="mt-2 text-xs muted">{fileLabel}</p>
            <button type="button" className="btn-ghost mt-3 text-sm" onClick={useDemoStatement}>
              Use demo statement (Raju)
            </button>
          </div>
        </SurfaceTile>

        {error ? (
          <SurfaceTile className="border border-red-500/35 bg-red-500/10">
            <p className="text-sm text-red-200">{error}</p>
          </SurfaceTile>
        ) : null}

        <div className="flex flex-wrap gap-3">
          <button type="submit" className="btn-primary text-sm" disabled={isSubmitting}>
            {isSubmitting ? "Reading statement..." : "See assessment"}
          </button>
          <ActionLink href="/persona-selection" variant="secondary" className="text-sm">
            Persona demo
          </ActionLink>
        </div>
      </form>

      <RbiNotice
        disclaimer="Cred-ible outputs are decision-support insights and should be combined with lender underwriting controls."
        retention="Data retention: uploaded files and derived signals may be retained for up to 30 days for audit and model monitoring."
      />
    </div>
  );
}
