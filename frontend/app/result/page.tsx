"use client";

import { ActionLink, SurfaceCard, SurfaceTile } from "@/components/ui/primitives";
import type { StoredScoreResult } from "@/lib/scoring";
import { SIMULATION_RESULT_KEY, loadScoreResult, loadParsedStatementResult } from "@/lib/scoring";
import { useEffect, useState } from "react";

import { SystemsOverview } from "@/components/dashboard/SystemsOverview";
import { ScoreVisualizer } from "@/components/dashboard/ScoreVisualizer";
import { ScoreBreakdown } from "@/components/dashboard/ScoreBreakdown";
import { ScoreInsights } from "@/components/dashboard/ScoreInsights";
import { FinancialFootprint } from "@/components/dashboard/FinancialFootprint";
import { RecentActivity } from "@/components/dashboard/RecentActivity";
import { SimulationAuditDisplay } from "@/components/SimulationAuditDisplay";
import { buildSimulationAnalysis, type SimulationAnalysisJson } from "@/lib/simulation-analysis";
import type { WhatIfSimulationResponse } from "@/lib/simulation-analysis";

export default function ResultPage() {
  const [storedResult, setStoredResult] = useState<StoredScoreResult | null>(null);
  const [simulationAnalysis, setSimulationAnalysis] = useState<SimulationAnalysisJson | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    const nextResult = loadScoreResult();
    if (!nextResult) {
      setLoadError("No score result found. Please run intake or demo processing first.");
      return;
    }
    setStoredResult(nextResult);

    const parsedStatement = loadParsedStatementResult();
    if (parsedStatement) {
      const simulationDataStr = typeof window !== "undefined" ? window.sessionStorage.getItem(SIMULATION_RESULT_KEY) : null;
      if (simulationDataStr) {
        try {
          const simulationResult = JSON.parse(simulationDataStr) as WhatIfSimulationResponse;
          const nextAnalysis = buildSimulationAnalysis(parsedStatement, nextResult, simulationResult);
          setSimulationAnalysis(nextAnalysis.json);
        } catch {
        }
      }
    }
  }, []);

  if (loadError) {
    return <SystemsOverview />;
  }

  if (!storedResult) {
    return (
      <SurfaceCard>
        <p className="text-sm muted">Loading score output...</p>
      </SurfaceCard>
    );
  }

  const { response } = storedResult;

  return (
    <div className="w-full max-w-[1400px] mx-auto text-slate-200 mb-12">
      <button 
        onClick={() => window.history.back()} 
        className="flex items-center gap-2 text-sm text-gray-400 hover:text-white transition-colors mb-6"
      >
        <svg xmlns="http://www.w3.org/2000/svg" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="m15 18-6-6 6-6"/></svg>
        Back to assessment
      </button>

      {storedResult.fallbackUsed ? (
        <p role="status" className="mb-6 rounded-xl border border-amber-500/30 bg-amber-500/10 p-4 text-sm text-slate-200">
          Offline estimate: the scoring service was unreachable, so the trained model was not used. The live score can
          be noticeably lower. Score this borrower again before relying on it.
          {storedResult.fallbackReason ? ` ${storedResult.fallbackReason}` : null}
        </p>
      ) : null}

      <div className="grid grid-cols-1 lg:grid-cols-[1.1fr_1.9fr] gap-6">
        <ScoreVisualizer response={response} />
        <ScoreBreakdown response={response} />
      </div>

      <SurfaceTile className="mt-6">
        <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
          <div>
            <h2 className="text-lg font-bold text-white">What would change this score?</h2>
            <p className="mt-1 text-sm muted">
              Adjust income stability, compliance and debt in the what-if simulator, starting from this result.
            </p>
          </div>
          <ActionLink href="/what-if" className="shrink-0 text-sm">
            Open what-if simulator
          </ActionLink>
        </div>
      </SurfaceTile>

      {/* Bottom Row - 3 Columns */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mt-6">
        <ScoreInsights response={response} />
      </div>

      {/* Track & Timeline Row */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6 mt-6">
        <FinancialFootprint response={response} />
        <RecentActivity response={response} />
      </div>

      {/* Simulation Audit - if available */}
      {simulationAnalysis && (
        <div className="mt-6">
          <SimulationAuditDisplay analysis={simulationAnalysis} />
        </div>
      )}
    </div>
  );
}
