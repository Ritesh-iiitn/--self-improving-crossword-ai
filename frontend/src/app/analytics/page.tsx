"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "@/lib/api";
import type { AnalyticsResponse } from "@/lib/types";
import {
  Badge,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  ErrorBanner,
  PageHeader,
  Skeleton,
} from "@/components/ui/primitives";

const TOOLTIP_STYLE = {
  backgroundColor: "#0f1623",
  border: "1px solid #2d3b52",
  borderRadius: "8px",
  fontSize: "12px",
};

export default function AnalyticsPage() {
  const [data, setData] = useState<AnalyticsResponse | null>(null);
  const [roundFilter, setRoundFilter] = useState("all");
  const [personaFilter, setPersonaFilter] = useState("all");
  const [dateFilter, setDateFilter] = useState("all");
  const [topicFilter, setTopicFilter] = useState("all");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.analytics({
        round: roundFilter,
        persona: personaFilter,
        news_date: dateFilter,
        topic: topicFilter,
      });
      setData(res);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load analytics");
    } finally {
      setLoading(false);
    }
  }, [roundFilter, personaFilter, dateFilter, topicFilter]);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="space-y-5">
      <PageHeader
        title="Analytics"
        description="Performance metrics aggregated directly from backend training rounds, persona attempt logs, and validated puzzles."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={roundFilter}
              onChange={(e) => setRoundFilter(e.target.value)}
              className="h-8 rounded-lg border border-[#1e293b] bg-[#0f1623] px-2.5 text-xs text-[#e6edf7] outline-none"
            >
              <option value="all">All Rounds</option>
              {[1, 2, 3, 4, 5].map((r) => (
                <option key={r} value={String(r)}>Round {r}</option>
              ))}
            </select>
            <select
              value={personaFilter}
              onChange={(e) => setPersonaFilter(e.target.value)}
              className="h-8 rounded-lg border border-[#1e293b] bg-[#0f1623] px-2.5 text-xs text-[#e6edf7] outline-none"
            >
              <option value="all">All Personas</option>
              <option value="sports_fan">Sports</option>
              <option value="entertainment_fan">Entertainment</option>
              <option value="current_affairs_fan">Current Affairs</option>
            </select>
            <select
              value={topicFilter}
              onChange={(e) => setTopicFilter(e.target.value)}
              className="h-8 rounded-lg border border-[#1e293b] bg-[#0f1623] px-2.5 text-xs text-[#e6edf7] outline-none"
            >
              <option value="all">All Topics</option>
              <option value="sports">Sports</option>
              <option value="entertainment">Entertainment</option>
              <option value="current_affairs">Current Affairs</option>
            </select>
            <select
              value={dateFilter}
              onChange={(e) => setDateFilter(e.target.value)}
              className="h-8 rounded-lg border border-[#1e293b] bg-[#0f1623] px-2.5 text-xs text-[#e6edf7] outline-none"
            >
              <option value="all">All Dates</option>
              {data?.available_dates.map((d) => (
                <option key={d} value={d}>{d}</option>
              ))}
            </select>
          </div>
        }
      />

      {error && <ErrorBanner message={error} onRetry={load} />}

      {/* Validation KPI row */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Card className="p-4">
          <div className="text-[11px] uppercase tracking-wider text-[#64748b]">Validation Success Rate</div>
          <div className="mt-2 font-mono text-2xl font-semibold text-[#34d399]">
            {data ? `${data.validation_success_rate_pct}%` : "—"}
          </div>
          <div className="text-[11px] text-[#8b9bb4]">Authoritative check_puzzle.py</div>
        </Card>
        <Card className="p-4">
          <div className="text-[11px] uppercase tracking-wider text-[#64748b]">Initial vs Final Loss</div>
          <div className="mt-2 font-mono text-2xl font-semibold text-[#60a5fa]">
            {data?.initial_loss !== null && data?.initial_loss !== undefined
              ? `${data.initial_loss.toFixed(1)} → ${data.final_loss?.toFixed(1) ?? "—"}`
              : "—"}
          </div>
          <div className="text-[11px] text-[#8b9bb4]">Training rounds objective</div>
        </Card>
        <Card className="p-4">
          <div className="text-[11px] uppercase tracking-wider text-[#64748b]">Evaluated Puzzles</div>
          <div className="mt-2 font-mono text-2xl font-semibold text-[#a78bfa]">
            {data?.total_puzzles ?? 0}
          </div>
          <div className="text-[11px] text-[#8b9bb4]">Matching active filters</div>
        </Card>
      </div>

      {loading ? (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          {Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-72" />)}
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>Average Words Solved by Round</CardTitle>
              <Badge tone="blue">Target: 5–6</Badge>
            </CardHeader>
            <CardContent className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data?.by_round || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="label" tick={{ fill: "#8b9bb4", fontSize: 11 }} />
                  <YAxis domain={[0, 8]} tick={{ fill: "#8b9bb4", fontSize: 11 }} />
                  <Tooltip contentStyle={TOOLTIP_STYLE} />
                  <Bar dataKey="avg_solved" name="Avg Solved" fill="#3b82f6" radius={[5, 5, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Persona-Wise Performance</CardTitle>
              <Badge tone="violet">Correct vs Incorrect</Badge>
            </CardHeader>
            <CardContent className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data?.persona_performance || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="persona" tick={{ fill: "#8b9bb4", fontSize: 11 }} />
                  <YAxis tick={{ fill: "#8b9bb4", fontSize: 11 }} />
                  <Tooltip contentStyle={TOOLTIP_STYLE} />
                  <Bar dataKey="correct" name="Correct" fill="#10b981" radius={[5, 5, 0, 0]} />
                  <Bar dataKey="incorrect" name="Incorrect" fill="#f43f5e" radius={[5, 5, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Topic-Wise Solving Performance</CardTitle>
              <Badge tone="cyan">Canonical topics</Badge>
            </CardHeader>
            <CardContent className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data?.topic_performance || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="topic" tick={{ fill: "#8b9bb4", fontSize: 11 }} />
                  <YAxis tick={{ fill: "#8b9bb4", fontSize: 11 }} />
                  <Tooltip contentStyle={TOOLTIP_STYLE} />
                  <Bar dataKey="correct" name="Correct" fill="#06b6d4" radius={[5, 5, 0, 0]} />
                  <Bar dataKey="incorrect" name="Incorrect" fill="#475569" radius={[5, 5, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Creator Quality & Loss Over Time</CardTitle>
              <Badge tone="emerald">Grid & Clue Quality</Badge>
            </CardHeader>
            <CardContent className="h-64">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={data?.by_round || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="label" tick={{ fill: "#8b9bb4", fontSize: 11 }} />
                  <YAxis domain={[0, 1]} tick={{ fill: "#8b9bb4", fontSize: 11 }} />
                  <Tooltip contentStyle={TOOLTIP_STYLE} />
                  <Line type="monotone" dataKey="grid_quality" name="Grid Quality" stroke="#8b5cf6" strokeWidth={2} />
                  <Line type="monotone" dataKey="avg_clue_quality" name="Clue Quality" stroke="#10b981" strokeWidth={2} />
                </LineChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>

          <Card className="lg:col-span-2">
            <CardHeader>
              <CardTitle>Clue Difficulty Distribution</CardTitle>
              <Badge tone="amber">Across validated reports</Badge>
            </CardHeader>
            <CardContent className="h-56">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data?.clue_difficulty_distribution || []}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
                  <XAxis dataKey="bucket" tick={{ fill: "#8b9bb4", fontSize: 11 }} />
                  <YAxis allowDecimals={false} tick={{ fill: "#8b9bb4", fontSize: 11 }} />
                  <Tooltip contentStyle={TOOLTIP_STYLE} />
                  <Bar dataKey="count" name="Puzzles" fill="#f59e0b" radius={[5, 5, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </CardContent>
          </Card>
        </div>
      )}
    </div>
  );
}
