"use client";

import React, { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { motion } from "framer-motion";
import {
  Activity,
  ArrowRight,
  Cpu,
  Grid3x3,
  Layers,
  Play,
  Sparkles,
  Target,
  TrendingUp,
  Zap,
} from "lucide-react";
import { api } from "@/lib/api";
import type { BackendEvent, DashboardData } from "@/lib/types";
import { formatDuration, formatTime } from "@/lib/utils";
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
  StatusDot,
  statusTone,
} from "@/components/ui/primitives";
import { useEventStream } from "@/hooks/use-event-stream";

export default function OverviewPage() {
  const [data, setData] = useState<DashboardData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const loadDashboard = useCallback(async () => {
    try {
      const res = await api.dashboard();
      setData(res);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadDashboard();
  }, [loadDashboard]);

  const handleEvent = useCallback(
    (_evt: BackendEvent) => {
      loadDashboard();
    },
    [loadDashboard]
  );
  useEventStream(handleEvent);

  const kpis = data?.kpis;
  const kpiCards = [
    {
      label: "Training Rounds",
      value: kpis?.total_training_rounds ?? 0,
      hint: "Automatic rounds completed",
      icon: TrendingUp,
      accent: "text-[#60a5fa]",
    },
    {
      label: "Puzzles Generated",
      value: kpis?.puzzles_generated ?? 0,
      hint: "Validated 9×9 crosswords",
      icon: Grid3x3,
      accent: "text-[#a78bfa]",
    },
    {
      label: "Avg Words Solved",
      value: kpis ? `${kpis.avg_words_solved.toFixed(2)} / 8` : "—",
      hint: "Target band: 5–6 words",
      icon: Target,
      accent: "text-[#34d399]",
    },
    {
      label: "Player Success Rate",
      value: kpis ? `${kpis.avg_success_rate_pct.toFixed(1)}%` : "—",
      hint: "Across all 3 personas",
      icon: Zap,
      accent: "text-[#22d3ee]",
    },
    {
      label: "Config Version",
      value: kpis ? `v${kpis.current_config_version}` : "—",
      hint: "Persistent optimizer state",
      icon: Layers,
      accent: "text-[#a78bfa]",
    },
    {
      label: "Agent Executions",
      value: kpis?.total_agent_executions ?? 0,
      hint: "Total pipeline stage runs",
      icon: Cpu,
      accent: "text-[#60a5fa]",
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="System Overview"
        description="Real-time status of News Crossword AI multi-agent pipelines, creator optimization, and persona evaluation."
        actions={
          <>
            <Link href="/studio">
              <Button variant="secondary" size="sm">
                <Grid3x3 className="h-3.5 w-3.5" />
                Open Studio
              </Button>
            </Link>
            <Link href="/agents">
              <Button size="sm">
                <Play className="h-3.5 w-3.5" />
                Agent Workspace
              </Button>
            </Link>
          </>
        }
      />

      {error && <ErrorBanner message={`Backend unreachable: ${error}`} onRetry={loadDashboard} />}

      {/* KPI Grid */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
        {loading
          ? Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-28" />)
          : kpiCards.map((item, idx) => (
              <motion.div
                key={item.label}
                initial={{ opacity: 0, y: 8 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.2, delay: idx * 0.03 }}
              >
                <Card className="h-full p-4 transition-colors hover:border-[#2d3b52]">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-medium uppercase tracking-wider text-[#64748b]">
                      {item.label}
                    </span>
                    <item.icon className={`h-4 w-4 ${item.accent}`} />
                  </div>
                  <div className="mt-3 font-mono text-2xl font-semibold tabular-nums text-[#f1f5f9]">
                    {item.value}
                  </div>
                  <div className="mt-1 text-[11px] text-[#8b9bb4]">{item.hint}</div>
                </Card>
              </motion.div>
            ))}
      </div>

      {/* Main split */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-3">
        {/* Agent Activity Timeline */}
        <Card className="lg:col-span-2">
          <CardHeader>
            <div className="flex items-center gap-2">
              <Activity className="h-4 w-4 text-[#06b6d4]" />
              <CardTitle>Agent Activity Timeline</CardTitle>
            </div>
            <Badge tone={statusTone(data?.workflow.status || "idle")}>
              <StatusDot status={data?.workflow.status || "idle"} />
              {data?.workflow.status || "idle"}
            </Badge>
          </CardHeader>
          <CardContent className="space-y-2.5">
            {loading ? (
              Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-14" />)
            ) : !data?.timeline.length ? (
              <EmptyState
                title="No live executions recorded yet"
                description="Start a training, generation, or evaluation workflow in Agent Workspace to stream real-time stage executions here."
                action={
                  <Link href="/agents">
                    <Button size="sm">Go to Agent Workspace</Button>
                  </Link>
                }
              />
            ) : (
              data.timeline.slice(0, 10).map((item) => (
                <div
                  key={item.id}
                  className="flex flex-col gap-2 rounded-lg border border-[#1e293b] bg-[#0b101b] p-3 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2">
                      <StatusDot status={item.status} />
                      <span className="text-sm font-medium text-[#e6edf7]">{item.agent_name}</span>
                      <Badge tone={statusTone(item.status)}>{item.status}</Badge>
                    </div>
                    <p className="mt-1 truncate text-xs text-[#8b9bb4]">{item.details}</p>
                    <div className="mt-2 h-1 w-full overflow-hidden rounded-full bg-[#1e293b]">
                      <div
                        className="h-full rounded-full transition-all duration-300"
                        style={{
                          width: `${item.progress}%`,
                          backgroundColor:
                            item.status === "failed"
                              ? "#f43f5e"
                              : item.status === "completed"
                              ? "#10b981"
                              : "#3b82f6",
                        }}
                      />
                    </div>
                  </div>
                  <div className="flex shrink-0 items-center gap-4 font-mono text-[11px] text-[#64748b] tabular-nums sm:flex-col sm:items-end sm:gap-1">
                    <span>{formatTime(item.start_time)}</span>
                    <span>{formatDuration(item.duration_ms)}</span>
                  </div>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        {/* Active LLM & Creator State */}
        <div className="space-y-5">
          <Card>
            <CardHeader>
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-[#8b5cf6]" />
                <CardTitle>Active LLM Runtime</CardTitle>
              </div>
              <Badge tone="violet" className="uppercase font-mono">
                {kpis?.llm_provider || "—"}
              </Badge>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              <div className="flex items-center justify-between rounded-lg border border-[#1e293b] bg-[#0b101b] px-3 py-2">
                <span className="text-[#8b9bb4]">Model</span>
                <span className="font-mono text-[#e6edf7]">{kpis?.active_model || "—"}</span>
              </div>
              <div className="flex items-center justify-between rounded-lg border border-[#1e293b] bg-[#0b101b] px-3 py-2">
                <span className="text-[#8b9bb4]">Status Message</span>
                <span className="max-w-[180px] truncate text-right text-[#cbd5e1]">
                  {data?.workflow.message || "Ready"}
                </span>
              </div>
              <Link href="/settings" className="inline-flex items-center gap-1.5 text-[#60a5fa] hover:underline">
                Configure provider & models
                <ArrowRight className="h-3 w-3" />
              </Link>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <div className="flex items-center gap-2">
                <TrendingUp className="h-4 w-4 text-[#10b981]" />
                <CardTitle>Creator Config Snapshot</CardTitle>
              </div>
              <Badge tone="emerald">v{data?.current_config.version ?? 1}</Badge>
            </CardHeader>
            <CardContent className="space-y-2.5 text-xs">
              {data?.current_config &&
                [
                  ["Overall Difficulty", data.current_config.overall_difficulty],
                  ["Clue Complexity", data.current_config.clue_complexity],
                  ["Answer Familiarity", data.current_config.answer_familiarity],
                  ["Hint Directness", data.current_config.clue_hint_directness],
                  ["Cross-Persona Balance", data.current_config.cross_persona_balance_weight],
                ].map(([label, val]) => (
                  <div key={label as string} className="space-y-1">
                    <div className="flex justify-between">
                      <span className="text-[#8b9bb4]">{label as string}</span>
                      <span className="font-mono text-[#e6edf7] tabular-nums">
                        {Number(val).toFixed(3)}
                      </span>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-[#1e293b]">
                      <div
                        className="h-full rounded-full bg-[#3b82f6]"
                        style={{ width: `${Math.round(Number(val) * 100)}%` }}
                      />
                    </div>
                  </div>
                ))}
              <Link href="/training" className="inline-flex items-center gap-1.5 pt-1 text-[#60a5fa] hover:underline">
                Inspect full learning history
                <ArrowRight className="h-3 w-3" />
              </Link>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
