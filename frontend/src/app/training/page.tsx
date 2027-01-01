"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  Line,
  LineChart,
  ReferenceArea,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { ArrowRight, Play, Target, TrendingDown } from "lucide-react";
import { api } from "@/lib/api";
import type { OptimizationHistoryResponse, TrainingRoundsResponse } from "@/lib/types";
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
import Link from "next/link";

export default function TrainingPage() {
  const [training, setTraining] = useState<TrainingRoundsResponse | null>(null);
  const [opt, setOpt] = useState<OptimizationHistoryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [tRes, oRes] = await Promise.all([
        api.trainingRounds(),
        api.optimizationHistory(),
      ]);
      setTraining(tRes);
      setOpt(oRes);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load training data");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const rounds = training?.summary?.rounds || [];
  const cfg = training?.summary?.final_config || training?.current_config;

  const chartData = rounds.map((r) => ({
    label: `R${r.round}`,
    avg: r.mean_words_solved,
    loss: r.combined_loss,
    sports: r.persona_scores.sports_fan ?? 0,
    entertainment: r.persona_scores.entertainment_fan ?? 0,
    current_affairs: r.persona_scores.current_affairs_fan ?? 0,
  }));

  return (
    <div className="space-y-5">
      <PageHeader
        title="Training & Self-Improvement"
        description="Automatic 5-round feedback loop optimizing Creator Agent difficulty parameters toward 5–6 solved words per persona."
        actions={
          <Link href="/agents">
            <Button size="sm">
              <Play className="h-3.5 w-3.5" />
              Run Training in Workspace
            </Button>
          </Link>
        }
      />

      {error && <ErrorBanner message={error} onRetry={load} />}

      {/* Target & Summary Banner */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
        <Card className="p-4">
          <div className="flex items-center justify-between text-[11px] uppercase tracking-wider text-[#64748b]">
            <span>Target Band</span>
            <Target className="h-4 w-4 text-[#10b981]" />
          </div>
          <div className="mt-2 font-mono text-2xl font-semibold text-[#34d399]">5–6 / 8</div>
          <div className="text-[11px] text-[#8b9bb4]">Per persona (zero penalty)</div>
        </Card>
        <Card className="p-4">
          <div className="text-[11px] uppercase tracking-wider text-[#64748b]">Rounds Logged</div>
          <div className="mt-2 font-mono text-2xl font-semibold text-[#f1f5f9]">
            {training?.summary?.rounds_completed ?? 0} / 5
          </div>
          <div className="text-[11px] text-[#8b9bb4]">
            Source: {training?.summary?.data_source || "—"}
          </div>
        </Card>
        <Card className="p-4">
          <div className="text-[11px] uppercase tracking-wider text-[#64748b]">Initial Loss (R1)</div>
          <div className="mt-2 font-mono text-2xl font-semibold text-[#fbbf24]">
            {training?.summary?.initial_loss?.toFixed(3) ?? "—"}
          </div>
          <div className="text-[11px] text-[#8b9bb4]">Before optimization</div>
        </Card>
        <Card className="p-4">
          <div className="flex items-center justify-between text-[11px] uppercase tracking-wider text-[#64748b]">
            <span>Current Config</span>
            <TrendingDown className="h-4 w-4 text-[#60a5fa]" />
          </div>
          <div className="mt-2 font-mono text-2xl font-semibold text-[#a78bfa]">
            v{cfg?.version ?? 1}
          </div>
          <div className="text-[11px] text-[#8b9bb4]">
            Difficulty: {cfg ? cfg.overall_difficulty.toFixed(3) : "—"}
          </div>
        </Card>
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Solved Words vs Target Band (5–6)</CardTitle>
            <Badge tone="emerald">Green zone = target</Badge>
          </CardHeader>
          <CardContent>
            {loading ? (
              <Skeleton className="h-64" />
            ) : !chartData.length ? (
              <EmptyState title="No training rounds yet" description="Run 5 training rounds to visualize learning progress." />
            ) : (
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <LineChart data={chartData} margin={{ top: 10, right: 16, left: -16, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <ReferenceArea y1={5} y2={6} fill="#10b981" fillOpacity={0.12} />
                    <XAxis dataKey="label" tick={{ fill: "#8b9bb4", fontSize: 11 }} />
                    <YAxis domain={[0, 8]} tick={{ fill: "#8b9bb4", fontSize: 11 }} />
                    <Tooltip contentStyle={{ backgroundColor: "#0f1623", border: "1px solid #2d3b52", borderRadius: "8px", fontSize: "12px" }} />
                    <Line type="monotone" dataKey="sports" name="Sports" stroke="#3b82f6" strokeWidth={2} />
                    <Line type="monotone" dataKey="entertainment" name="Entertainment" stroke="#8b5cf6" strokeWidth={2} />
                    <Line type="monotone" dataKey="current_affairs" name="Current Affairs" stroke="#06b6d4" strokeWidth={2} />
                  </LineChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Objective Loss Across Training Rounds</CardTitle>
            <Badge tone="cyan">Lower is better</Badge>
          </CardHeader>
          <CardContent>
            {loading ? (
              <Skeleton className="h-64" />
            ) : !chartData.length ? (
              <EmptyState title="No loss curve yet" description="Complete training rounds to plot objective loss." />
            ) : (
              <div className="h-64 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={chartData} margin={{ top: 10, right: 16, left: -10, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                    <XAxis dataKey="label" tick={{ fill: "#8b9bb4", fontSize: 11 }} />
                    <YAxis tick={{ fill: "#8b9bb4", fontSize: 11 }} />
                    <Tooltip contentStyle={{ backgroundColor: "#0f1623", border: "1px solid #2d3b52", borderRadius: "8px", fontSize: "12px" }} />
                    <Area type="monotone" dataKey="loss" name="Combined Loss" stroke="#f59e0b" fill="#f59e0b" fillOpacity={0.18} strokeWidth={2} />
                  </AreaChart>
                </ResponsiveContainer>
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* 5-Round Timeline + Optimization Diffs */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="space-y-3 lg:col-span-8">
          <h2 className="text-sm font-semibold text-[#e6edf7]">Round-by-Round Optimization Timeline</h2>
          {!rounds.length ? (
            <EmptyState title="No optimization history" description="Run automatic training to inspect parameter transitions." />
          ) : (
            rounds.map((r) => (
              <Card key={r.puzzle_id} className="p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5">
                    <Badge tone="blue" className="font-mono">
                      Round {r.round}
                    </Badge>
                    <span className="text-sm font-semibold text-[#f1f5f9]">{r.puzzle_id}</span>
                    <span className="font-mono text-xs text-[#64748b]">{r.news_date}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge tone="violet" className="font-mono">
                      v{r.config_version_used} <ArrowRight className="h-3 w-3" /> v{r.config_version_next}
                    </Badge>
                    <Badge tone={r.combined_loss <= 2.5 ? "emerald" : "amber"} className="font-mono">
                      Loss {r.combined_loss.toFixed(3)}
                    </Badge>
                  </div>
                </div>

                <div className="mt-3 grid grid-cols-3 gap-2 text-xs">
                  {Object.entries(r.persona_scores).map(([p, s]) => (
                    <div key={p} className="rounded-lg border border-[#1e293b] bg-[#090d16] px-3 py-2 flex items-center justify-between">
                      <span className="truncate text-[#8b9bb4]">{personaLabel(p).replace(" Enthusiast", "")}</span>
                      <span className="font-mono font-semibold text-[#f1f5f9]">
                        {s}/8{r.persona_gave_up?.[p] ? " (Gave up)" : ""}
                      </span>
                    </div>
                  ))}
                </div>

                {r.identified_problems?.length > 0 && (
                  <div className="mt-3 space-y-1">
                    {r.identified_problems.map((prob, i) => (
                      <div key={i} className="text-[11px] text-[#cbd5e1]">
                        • {prob}
                      </div>
                    ))}
                  </div>
                )}

                {Object.keys(r.parameters_changed || {}).length > 0 && (
                  <div className="mt-3 flex flex-wrap gap-1.5 border-t border-[#1e293b] pt-2.5">
                    {Object.entries(r.parameters_changed).map(([key, diff]) => (
                      <span
                        key={key}
                        className="rounded-md border border-[#1e293b] bg-[#090d16] px-2 py-1 font-mono text-[10px] text-[#93c5fd]"
                      >
                        {key}: {typeof diff.from === "object" ? JSON.stringify(diff.from) : String(diff.from)} →{" "}
                        {typeof diff.to === "object" ? JSON.stringify(diff.to) : String(diff.to)}
                      </span>
                    ))}
                  </div>
                )}
              </Card>
            ))
          )}
        </div>

        {/* Learned Config Parameters */}
        <Card className="h-fit lg:col-span-4">
          <CardHeader>
            <CardTitle>Learned Creator Parameters</CardTitle>
            <Badge tone="emerald">v{cfg?.version ?? 1}</Badge>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            {cfg && (
              <>
                <div className="space-y-2">
                  {[
                    ["Overall Difficulty", cfg.overall_difficulty],
                    ["Clue Complexity", cfg.clue_complexity],
                    ["Answer Familiarity", cfg.answer_familiarity],
                    ["Relevance Threshold", cfg.news_relevance_threshold],
                    ["Hint Directness", cfg.clue_hint_directness],
                    ["Persona Balance Wt.", cfg.cross_persona_balance_weight],
                    ["Learning Rate", cfg.learning_rate],
                  ].map(([k, v]) => (
                    <div key={k as string} className="flex items-center justify-between rounded-lg border border-[#1e293b] bg-[#090d16] px-3 py-2">
                      <span className="text-[#8b9bb4]">{k as string}</span>
                      <span className="font-mono text-[#e6edf7]">{Number(v).toFixed(4)}</span>
                    </div>
                  ))}
                  <div className="flex items-center justify-between rounded-lg border border-[#1e293b] bg-[#090d16] px-3 py-2">
                    <span className="text-[#8b9bb4]">Word Length Pref.</span>
                    <span className="font-mono text-[#e6edf7]">
                      {cfg.preferred_word_length_min}–{cfg.preferred_word_length_max} letters
                    </span>
                  </div>
                  <div className="flex items-center justify-between rounded-lg border border-[#1e293b] bg-[#090d16] px-3 py-2">
                    <span className="text-[#8b9bb4]">Max Words / Topic</span>
                    <span className="font-mono text-[#e6edf7]">{cfg.max_words_per_topic}</span>
                  </div>
                </div>

                <div className="border-t border-[#1e293b] pt-3">
                  <div className="mb-2 text-[10px] font-semibold uppercase tracking-wider text-[#64748b]">
                    Topic Selection Weights
                  </div>
                  <div className="space-y-1.5">
                    {Object.entries(cfg.topic_weights).map(([t, w]) => (
                      <div key={t} className="flex items-center justify-between font-mono text-[11px]">
                        <span className="capitalize text-[#94a3b8]">{t.replace("_", " ")}</span>
                        <span className="text-[#22d3ee]">{Number(w).toFixed(3)}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </>
            )}
            <div className="rounded-lg border border-[#1e293b] bg-[#090d16] p-2.5 text-[11px] text-[#8b9bb4]">
              Logged optimization records: <span className="font-mono text-[#cbd5e1]">{opt?.history.length ?? 0}</span>. Updates remain fully automatic between training rounds.
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
