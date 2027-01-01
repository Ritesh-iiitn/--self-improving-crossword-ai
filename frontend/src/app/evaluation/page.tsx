"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { CheckCircle2, Download, Loader2, Lock, Play, ShieldCheck } from "lucide-react";
import { api } from "@/lib/api";
import type { EvaluationOverviewResponse } from "@/lib/types";
import { personaLabel } from "@/lib/utils";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  EmptyState,
  ErrorBanner,
  PageHeader,
  Skeleton,
} from "@/components/ui/primitives";

export default function EvaluationPage() {
  const [data, setData] = useState<EvaluationOverviewResponse | null>(null);
  const [dates, setDates] = useState(["2026-12-27", "2026-12-29", "2026-12-31"]);
  const [sourceMode, setSourceMode] = useState<"fixture" | "live">("fixture");
  const [llmProvider, setLlmProvider] = useState<"groq" | "gemini" | "heuristic">("heuristic");
  const [starting, setStarting] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await api.evaluations();
      setData(res);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load evaluation data");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleStart = async () => {
    setStarting(true);
    setError(null);
    setNotice(null);
    try {
      await api.startEvaluation({
        dates,
        source_mode: sourceMode,
        llm_provider: llmProvider,
      });
      setNotice("Evaluation workflow started with frozen config. Monitor live progress in Agent Workspace.");
      setTimeout(load, 1500);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start evaluation");
    } finally {
      setStarting(false);
    }
  };

  const evals = data?.summary?.evaluations || [];
  const evalMeanLoss = evals.length
    ? evals.reduce((sum, e) => sum + e.combined_loss, 0) / evals.length
    : null;
  const initLoss = data?.training_baseline.initial_loss;
  const improvementPct =
    initLoss && evalMeanLoss !== null && initLoss > 0
      ? ((initLoss - evalMeanLoss) / initLoss) * 100
      : null;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Final Evaluation"
        description="Evaluate the frozen learned Creator configuration on 3 unseen news dates. Evaluation never updates creator parameters."
        actions={
          <Badge tone="cyan">
            <Lock className="h-3 w-3" />
            Config Frozen: v{data?.frozen_config.version ?? 1}
          </Badge>
        }
      />

      {error && <ErrorBanner message={error} onRetry={load} />}
      {notice && (
        <div className="rounded-xl border border-[#3b82f6]/30 bg-[#3b82f6]/10 px-4 py-3 text-xs text-[#93c5fd]">
          {notice}{" "}
          <Link href="/agents" className="underline font-medium">
            Open Agent Workspace
          </Link>
        </div>
      )}

      {/* Launch Evaluation */}
      <Card>
        <CardHeader>
          <CardTitle>Run Unseen-Date Evaluation</CardTitle>
          <Badge tone="emerald">Anti-leakage enforced</Badge>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-6">
            {[0, 1, 2].map((idx) => (
              <div key={idx}>
                <label className="mb-1 block text-[11px] text-[#8b9bb4]">
                  Eval Date {idx + 1} {idx === 2 ? "(day before)" : ""}
                </label>
                <input
                  type="date"
                  value={dates[idx]}
                  onChange={(e) => {
                    const copy = [...dates];
                    copy[idx] = e.target.value;
                    setDates(copy);
                  }}
                  className="h-9 w-full rounded-lg border border-[#1e293b] bg-[#090d16] px-2.5 text-xs text-[#e6edf7] outline-none"
                />
              </div>
            ))}
            <div>
              <label className="mb-1 block text-[11px] text-[#8b9bb4]">Source</label>
              <select
                value={sourceMode}
                onChange={(e) => setSourceMode(e.target.value as "fixture" | "live")}
                className="h-9 w-full rounded-lg border border-[#1e293b] bg-[#090d16] px-2.5 text-xs text-[#e6edf7] outline-none"
              >
                <option value="fixture">Offline Fixture</option>
                <option value="live">Live GDELT / RSS</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[11px] text-[#8b9bb4]">LLM</label>
              <select
                value={llmProvider}
                onChange={(e) => setLlmProvider(e.target.value as "groq" | "gemini" | "heuristic")}
                className="h-9 w-full rounded-lg border border-[#1e293b] bg-[#090d16] px-2.5 text-xs text-[#e6edf7] outline-none"
              >
                <option value="heuristic">Heuristic</option>
                <option value="groq">Groq</option>
                <option value="gemini">Gemini</option>
              </select>
            </div>
            <div className="flex items-end">
              <Button className="w-full" onClick={handleStart} disabled={starting}>
                {starting ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
                Start Evaluation
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Improvement Report Summary */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Card className="p-4">
          <div className="text-[11px] uppercase tracking-wider text-[#64748b]">Training Baseline Loss (R1)</div>
          <div className="mt-2 font-mono text-2xl font-semibold text-[#fbbf24]">
            {initLoss !== null && initLoss !== undefined ? initLoss.toFixed(3) : "—"}
          </div>
        </Card>
        <Card className="p-4">
          <div className="text-[11px] uppercase tracking-wider text-[#64748b]">Mean Unseen Eval Loss</div>
          <div className="mt-2 font-mono text-2xl font-semibold text-[#34d399]">
            {evalMeanLoss !== null ? evalMeanLoss.toFixed(3) : "—"}
          </div>
        </Card>
        <Card className="p-4">
          <div className="text-[11px] uppercase tracking-wider text-[#64748b]">Measured Loss Reduction</div>
          <div className="mt-2 font-mono text-2xl font-semibold text-[#60a5fa]">
            {improvementPct !== null ? `${improvementPct.toFixed(1)}%` : "—"}
          </div>
        </Card>
      </div>

      {/* 3 Final Puzzle Cards */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        {loading ? (
          Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-60" />)
        ) : !evals.length ? (
          <div className="lg:col-span-3">
            <EmptyState
              title="No final evaluation outputs yet"
              description="Click Start Evaluation above to generate and validate final-1.json, final-2.json, and final-3.json."
            />
          </div>
        ) : (
          evals.map((ev) => (
            <Card key={ev.puzzle_id} className="flex flex-col p-5">
              <div className="flex items-start justify-between">
                <div>
                  <h3 className="text-base font-semibold text-[#f1f5f9]">{ev.puzzle_id}.json</h3>
                  <p className="font-mono text-xs text-[#8b9bb4]">{ev.news_date}</p>
                </div>
                <Badge tone={ev.validation_status === "PASS" ? "emerald" : "rose"}>
                  <CheckCircle2 className="h-3 w-3" />
                  {ev.validation_status}
                </Badge>
              </div>

              <div className="mt-4 space-y-2 text-xs">
                {Object.entries(ev.persona_scores).map(([p, s]) => (
                  <div key={p} className="flex items-center justify-between rounded-lg border border-[#1e293b] bg-[#090d16] px-3 py-2">
                    <span className="text-[#94a3b8]">{personaLabel(p)}</span>
                    <span className="font-mono font-semibold text-[#e6edf7]">
                      {s}/8 {ev.persona_gave_up?.[p] ? "(Gave up)" : ""}
                    </span>
                  </div>
                ))}
              </div>

              <div className="mt-4 flex items-center justify-between border-t border-[#1e293b] pt-3 font-mono text-[11px] text-[#8b9bb4]">
                <span>Loss: {ev.combined_loss.toFixed(3)}</span>
                <span>Grid: {ev.grid_quality_score.toFixed(3)}</span>
                <span>Cfg v{ev.frozen_config_version}</span>
              </div>

              <div className="mt-4 flex gap-2">
                <Link href="/studio" className="flex-1">
                  <Button variant="secondary" size="sm" className="w-full">
                    <ShieldCheck className="h-3.5 w-3.5" />
                    Inspect
                  </Button>
                </Link>
                <a href={api.puzzleDownloadUrl(ev.puzzle_id)} className="flex-1">
                  <Button size="sm" className="w-full">
                    <Download className="h-3.5 w-3.5" />
                    Download
                  </Button>
                </a>
              </div>
            </Card>
          ))
        )}
      </div>
    </div>
  );
}
