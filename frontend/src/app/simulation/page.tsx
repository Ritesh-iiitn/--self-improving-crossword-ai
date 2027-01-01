"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { CheckCircle2, Loader2, Play, ShieldAlert, XCircle } from "lucide-react";
import { api } from "@/lib/api";
import type { PuzzleSummary, SimulationDetail } from "@/lib/types";
import { cn, personaLabel, topicLabel } from "@/lib/utils";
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

const PERSONA_META = [
  {
    key: "sports_fan",
    name: "Sports Enthusiast",
    full: "Sports",
    headlines: "Entertainment, Politics, Business, Tech, Other",
    limit: 3,
    accent: "text-[#60a5fa] border-[#3b82f6]/30 bg-[#3b82f6]/10",
  },
  {
    key: "entertainment_fan",
    name: "Entertainment Enthusiast",
    full: "Entertainment",
    headlines: "Sports, Politics, Business, Tech, Other",
    limit: 4,
    accent: "text-[#a78bfa] border-[#8b5cf6]/30 bg-[#8b5cf6]/10",
  },
  {
    key: "current_affairs_fan",
    name: "Current Affairs Enthusiast",
    full: "Politics, Business & Technology",
    headlines: "Sports, Entertainment, Other",
    limit: 6,
    accent: "text-[#22d3ee] border-[#06b6d4]/30 bg-[#06b6d4]/10",
  },
];

export default function PlayerSimulationPage() {
  const [puzzles, setPuzzles] = useState<PuzzleSummary[]>([]);
  const [selectedPuzzleId, setSelectedPuzzleId] = useState<string>("");
  const [sim, setSim] = useState<SimulationDetail | null>(null);
  const [activePersona, setActivePersona] = useState<string>("sports_fan");
  const [sourceMode, setSourceMode] = useState<"fixture" | "live">("fixture");
  const [llmProvider, setLlmProvider] = useState<"groq" | "gemini" | "heuristic">("heuristic");
  const [running, setRunning] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadPuzzles = useCallback(async () => {
    try {
      const res = await api.puzzles();
      setPuzzles(res.puzzles);
      if (res.puzzles.length && !selectedPuzzleId) {
        setSelectedPuzzleId(res.puzzles[0].puzzle_id);
      }
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load puzzles");
    } finally {
      setLoading(false);
    }
  }, [selectedPuzzleId]);

  useEffect(() => {
    loadPuzzles();
  }, [loadPuzzles]);

  useEffect(() => {
    if (!selectedPuzzleId) return;
    api
      .simulationDetail(selectedPuzzleId)
      .then((res) => setSim(res))
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load simulation"));
  }, [selectedPuzzleId]);

  const handleRunFresh = async () => {
    if (!selectedPuzzleId) return;
    setRunning(true);
    setError(null);
    try {
      const res = await api.startSimulation({
        puzzle_id: selectedPuzzleId,
        source_mode: sourceMode,
        llm_provider: llmProvider,
      });
      setSim(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Simulation failed");
    } finally {
      setRunning(false);
    }
  };

  const chartData = PERSONA_META.map((m) => {
    const p = sim?.personas[m.key];
    return {
      name: m.name.replace(" Enthusiast", ""),
      Solved: p?.words_solved ?? 0,
      Incorrect: p?.incorrect_attempts ?? 0,
    };
  });

  const activeSim = sim?.personas[activePersona];

  return (
    <div className="space-y-5">
      <PageHeader
        title="Player Simulation"
        description="Three isolated personas solve the same crossword using strictly filtered news access. Hidden answers and grids are never exposed."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={selectedPuzzleId}
              onChange={(e) => setSelectedPuzzleId(e.target.value)}
              className="h-8 rounded-lg border border-[#1e293b] bg-[#0f1623] px-2.5 text-xs text-[#e6edf7] outline-none"
            >
              {puzzles.map((p) => (
                <option key={p.puzzle_id} value={p.puzzle_id}>
                  {p.puzzle_id} ({p.news_date})
                </option>
              ))}
            </select>
            <select
              value={sourceMode}
              onChange={(e) => setSourceMode(e.target.value as "fixture" | "live")}
              className="h-8 rounded-lg border border-[#1e293b] bg-[#0f1623] px-2.5 text-xs text-[#e6edf7] outline-none"
            >
              <option value="fixture">Offline Fixture</option>
              <option value="live">Live News</option>
            </select>
            <select
              value={llmProvider}
              onChange={(e) => setLlmProvider(e.target.value as "groq" | "gemini" | "heuristic")}
              className="h-8 rounded-lg border border-[#1e293b] bg-[#0f1623] px-2.5 text-xs text-[#e6edf7] outline-none"
            >
              <option value="heuristic">Heuristic</option>
              <option value="groq">Groq</option>
              <option value="gemini">Gemini</option>
            </select>
            <Button size="sm" onClick={handleRunFresh} disabled={running || !selectedPuzzleId}>
              {running ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
              Run Simulation
            </Button>
          </div>
        }
      />

      {error && <ErrorBanner message={error} onRetry={loadPuzzles} />}

      {/* Persona Cards */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        {loading
          ? Array.from({ length: 3 }).map((_, i) => <Skeleton key={i} className="h-48" />)
          : PERSONA_META.map((meta) => {
              const p = sim?.personas[meta.key];
              const isSelected = activePersona === meta.key;
              return (
                <Card
                  key={meta.key}
                  onClick={() => setActivePersona(meta.key)}
                  className={cn(
                    "cursor-pointer p-4 transition-all",
                    isSelected
                      ? "border-[#3b82f6] bg-[#131d30]"
                      : "hover:border-[#2d3b52]"
                  )}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h3 className="text-sm font-semibold text-[#f1f5f9]">{meta.name}</h3>
                      <p className="mt-0.5 text-[11px] text-[#8b9bb4]">
                        Full: <span className="text-[#cbd5e1]">{meta.full}</span>
                      </p>
                      <p className="text-[10px] text-[#64748b]">Headlines only: {meta.headlines}</p>
                    </div>
                    <Badge tone={p?.gave_up ? "rose" : "emerald"}>
                      {p?.gave_up ? "Gave Up" : "Completed"}
                    </Badge>
                  </div>

                  <div className="mt-4 grid grid-cols-3 gap-2 text-center font-mono">
                    <div className="rounded-lg border border-[#1e293b] bg-[#090d16] p-2">
                      <div className="text-[10px] text-[#64748b]">Solved</div>
                      <div className="mt-0.5 text-lg font-semibold text-[#34d399]">
                        {p?.words_solved ?? 0}/8
                      </div>
                    </div>
                    <div className="rounded-lg border border-[#1e293b] bg-[#090d16] p-2">
                      <div className="text-[10px] text-[#64748b]">Misses</div>
                      <div className="mt-0.5 text-lg font-semibold text-[#fb7185]">
                        {p?.incorrect_attempts ?? 0}
                      </div>
                    </div>
                    <div className="rounded-lg border border-[#1e293b] bg-[#090d16] p-2">
                      <div className="text-[10px] text-[#64748b]">Max Streak</div>
                      <div className="mt-0.5 text-lg font-semibold text-[#e6edf7]">
                        {p?.max_consecutive_misses ?? 0}/{meta.limit}
                      </div>
                    </div>
                  </div>
                </Card>
              );
            })}
      </div>

      {/* Attempt Playback + Comparison Chart */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <Card className="lg:col-span-7">
          <CardHeader>
            <div>
              <CardTitle>Chronological Playback — {personaLabel(activePersona)}</CardTitle>
              <p className="text-[11px] text-[#8b9bb4]">
                Every attempt recorded against isolated news knowledge & streak reset rules
              </p>
            </div>
            <Badge tone="cyan">
              <ShieldAlert className="h-3 w-3" />
              Answer-Isolated
            </Badge>
          </CardHeader>
          <CardContent className="max-h-[420px] space-y-2 overflow-y-auto">
            {!activeSim?.attempts?.length ? (
              <EmptyState
                title="No attempt trace available"
                description="Select a puzzle or click Run Simulation to generate player attempts."
              />
            ) : (
              activeSim.attempts.map((att, idx) => (
                <div
                  key={`${att.word_id}-${idx}`}
                  className={cn(
                    "flex items-start justify-between gap-3 rounded-lg border p-3 text-xs",
                    att.correct
                      ? "border-[#10b981]/30 bg-[#10b981]/8"
                      : "border-[#f43f5e]/25 bg-[#f43f5e]/6"
                  )}
                >
                  <div className="flex items-start gap-2.5 min-w-0">
                    {att.correct ? (
                      <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#10b981]" />
                    ) : (
                      <XCircle className="mt-0.5 h-4 w-4 shrink-0 text-[#f43f5e]" />
                    )}
                    <div className="min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono font-semibold text-[#f1f5f9]">
                          #{idx + 1} • {att.word_id}
                        </span>
                        <Badge tone="neutral">{topicLabel(att.topic)}</Badge>
                        <span className="font-mono text-[#cbd5e1]">
                          Guess: {att.guess || "(empty)"}
                        </span>
                      </div>
                      {att.clue && (
                        <p className="mt-1 text-[11px] text-[#8b9bb4]">{att.clue}</p>
                      )}
                    </div>
                  </div>
                  <div className="shrink-0 text-right font-mono text-[11px] text-[#94a3b8]">
                    Streak: {att.consecutive_misses_after}/{activeSim.miss_limit}
                  </div>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        <Card className="lg:col-span-5">
          <CardHeader>
            <CardTitle>Persona Comparison</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="h-[340px] w-full">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData} margin={{ top: 10, right: 12, left: -16, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="name" tick={{ fill: "#8b9bb4", fontSize: 11 }} />
                  <YAxis domain={[0, 8]} tick={{ fill: "#8b9bb4", fontSize: 11 }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "#0f1623",
                      border: "1px solid #2d3b52",
                      borderRadius: "8px",
                      fontSize: "12px",
                    }}
                  />
                  <Bar dataKey="Solved" fill="#10b981" radius={[5, 5, 0, 0]} />
                  <Bar dataKey="Incorrect" fill="#f43f5e" radius={[5, 5, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
