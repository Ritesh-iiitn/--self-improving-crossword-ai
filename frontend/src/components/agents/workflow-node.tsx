"use client";

import React from "react";
import { Handle, Position, type NodeProps } from "@xyflow/react";
import {
  BarChart3,
  FileText,
  Filter,
  Grid3x3,
  Newspaper,
  PenTool,
  ShieldCheck,
  Sparkles,
  Tags,
  TrendingUp,
  Users,
} from "lucide-react";
import type { AgentInfo } from "@/lib/types";
import { cn, formatDuration } from "@/lib/utils";
import { StatusDot } from "@/components/ui/primitives";

const ICON_MAP: Record<string, React.ComponentType<{ className?: string }>> = {
  newspaper: Newspaper,
  "file-text": FileText,
  tags: Tags,
  filter: Filter,
  sparkles: Sparkles,
  "pen-tool": PenTool,
  "grid-3x3": Grid3x3,
  "shield-check": ShieldCheck,
  users: Users,
  "bar-chart-3": BarChart3,
  "trending-up": TrendingUp,
};

const GROUP_ACCENT: Record<string, string> = {
  news: "text-[#60a5fa] bg-[#3b82f6]/12 border-[#3b82f6]/25",
  creator: "text-[#a78bfa] bg-[#8b5cf6]/12 border-[#8b5cf6]/25",
  player: "text-[#22d3ee] bg-[#06b6d4]/12 border-[#06b6d4]/25",
  learning: "text-[#34d399] bg-[#10b981]/12 border-[#10b981]/25",
};

export interface WorkflowNodeData extends Record<string, unknown> {
  agent: AgentInfo;
  selected?: boolean;
}

export function AgentWorkflowNode({ data }: NodeProps) {
  const { agent, selected } = data as WorkflowNodeData;
  const Icon = ICON_MAP[agent.icon] || Sparkles;
  const running = agent.status === "running";
  const failed = agent.status === "failed";
  const completed = agent.status === "completed";

  return (
    <div
      className={cn(
        "w-[232px] rounded-xl border bg-[#0f1623] p-3.5 transition-all cursor-pointer",
        running
          ? "border-[#3b82f6] shadow-[0_0_24px_rgba(59,130,246,0.22)]"
          : failed
          ? "border-[#f43f5e]/70 shadow-[0_0_16px_rgba(244,63,94,0.16)]"
          : selected
          ? "border-[#60a5fa] bg-[#141d2e]"
          : completed
          ? "border-[#10b981]/40 hover:border-[#10b981]/70"
          : "border-[#1e293b] hover:border-[#334155]"
      )}
    >
      <Handle
        type="target"
        position={Position.Top}
        className="!h-2 !w-2 !border-[#090d16] !bg-[#475569]"
      />
      <div className="flex items-start justify-between gap-2">
        <div
          className={cn(
            "flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border",
            GROUP_ACCENT[agent.group] || GROUP_ACCENT.news
          )}
        >
          <Icon className="h-4 w-4" />
        </div>
        <div className="flex items-center gap-1.5 rounded-full border border-[#1e293b] bg-[#090d16] px-2 py-0.5 text-[10px] font-medium capitalize text-[#cbd5e1]">
          <StatusDot status={agent.status} />
          {agent.status}
        </div>
      </div>

      <div className="mt-2.5">
        <div className="text-[13px] font-semibold tracking-tight text-[#f1f5f9]">
          {agent.name}
        </div>
        <p className="mt-0.5 line-clamp-2 text-[11px] leading-snug text-[#8b9bb4]">
          {agent.current_task || agent.description}
        </p>
      </div>

      <div className="mt-2.5 flex items-center justify-between border-t border-[#1e293b] pt-2 text-[10px] font-mono text-[#64748b] tabular-nums">
        <span>{formatDuration(agent.duration_ms)}</span>
        <span className="flex items-center gap-1">
          <span className={agent.input_summary ? "text-[#34d399]" : "text-[#475569]"}>IN</span>
          <span>•</span>
          <span className={agent.output_summary ? "text-[#22d3ee]" : "text-[#475569]"}>OUT</span>
        </span>
      </div>

      {running && (
        <div className="mt-2 h-1 w-full overflow-hidden rounded-full bg-[#1e293b]">
          <div
            className="h-full rounded-full bg-[#3b82f6] transition-all duration-300"
            style={{ width: `${Math.max(12, agent.progress)}%` }}
          />
        </div>
      )}

      <Handle
        type="source"
        position={Position.Bottom}
        className="!h-2 !w-2 !border-[#090d16] !bg-[#475569]"
      />
    </div>
  );
}
