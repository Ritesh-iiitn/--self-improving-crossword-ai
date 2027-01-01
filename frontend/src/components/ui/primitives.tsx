"use client";

import React from "react";
import { AlertCircle, Inbox } from "lucide-react";
import { cn } from "@/lib/utils";
import type { AgentStatus } from "@/lib/types";

export function Card({
  className,
  children,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        "rounded-xl border border-[#1e293b] bg-[#0f1623] shadow-[0_1px_2px_rgba(0,0,0,0.35)]",
        className
      )}
      {...props}
    >
      {children}
    </div>
  );
}

export function CardHeader({
  className,
  children,
}: {
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div className={cn("flex items-center justify-between px-5 pt-4 pb-2", className)}>
      {children}
    </div>
  );
}

export function CardTitle({
  className,
  children,
}: {
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <h3 className={cn("text-sm font-medium text-[#e6edf7] tracking-tight", className)}>
      {children}
    </h3>
  );
}

export function CardContent({
  className,
  children,
}: {
  className?: string;
  children: React.ReactNode;
}) {
  return <div className={cn("px-5 pb-5 pt-1", className)}>{children}</div>;
}

export function Button({
  variant = "primary",
  size = "md",
  className,
  children,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "secondary" | "danger" | "ghost";
  size?: "sm" | "md" | "lg";
}) {
  const styles = {
    primary:
      "bg-[#3b82f6] text-white hover:bg-[#2563eb] border border-[#3b82f6]/60 disabled:opacity-50",
    secondary:
      "bg-[#141d2e] text-[#e6edf7] hover:bg-[#1b273d] border border-[#24324a] disabled:opacity-50",
    danger:
      "bg-[#f43f5e]/15 text-[#fb7185] hover:bg-[#f43f5e]/25 border border-[#f43f5e]/30 disabled:opacity-50",
    ghost:
      "bg-transparent text-[#8b9bb4] hover:text-[#e6edf7] hover:bg-[#141d2e] border border-transparent",
  };
  const sizes = {
    sm: "h-8 px-3 text-xs gap-1.5",
    md: "h-9 px-3.5 text-sm gap-2",
    lg: "h-10 px-5 text-sm gap-2",
  };
  return (
    <button
      className={cn(
        "inline-flex items-center justify-center rounded-lg font-medium transition-colors cursor-pointer disabled:cursor-not-allowed whitespace-nowrap",
        styles[variant],
        sizes[size],
        className
      )}
      {...props}
    >
      {children}
    </button>
  );
}

export function Badge({
  tone = "neutral",
  className,
  children,
}: {
  tone?: "neutral" | "blue" | "violet" | "cyan" | "emerald" | "amber" | "rose";
  className?: string;
  children: React.ReactNode;
}) {
  const tones = {
    neutral: "bg-[#1e293b]/80 text-[#cbd5e1] border-[#334155]/60",
    blue: "bg-[#3b82f6]/12 text-[#60a5fa] border-[#3b82f6]/25",
    violet: "bg-[#8b5cf6]/12 text-[#a78bfa] border-[#8b5cf6]/25",
    cyan: "bg-[#06b6d4]/12 text-[#22d3ee] border-[#06b6d4]/25",
    emerald: "bg-[#10b981]/12 text-[#34d399] border-[#10b981]/25",
    amber: "bg-[#f59e0b]/12 text-[#fbbf24] border-[#f59e0b]/25",
    rose: "bg-[#f43f5e]/12 text-[#fb7185] border-[#f43f5e]/25",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium tracking-wide",
        tones[tone],
        className
      )}
    >
      {children}
    </span>
  );
}

export function statusTone(status: AgentStatus | string): "neutral" | "blue" | "amber" | "emerald" | "rose" {
  switch (status) {
    case "running":
      return "blue";
    case "queued":
      return "amber";
    case "completed":
    case "ok":
    case "PASS":
      return "emerald";
    case "failed":
    case "stopped":
      return "rose";
    default:
      return "neutral";
  }
}

export function StatusDot({ status }: { status: AgentStatus | string }) {
  const color =
    status === "running"
      ? "bg-[#3b82f6] animate-pulse"
      : status === "completed" || status === "ok"
      ? "bg-[#10b981]"
      : status === "queued"
      ? "bg-[#f59e0b]"
      : status === "failed"
      ? "bg-[#f43f5e]"
      : "bg-[#64748b]";
  return <span className={cn("inline-block h-2 w-2 rounded-full", color)} />;
}

export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description: string;
  actions?: React.ReactNode;
}) {
  return (
    <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-[#f1f5f9]">{title}</h1>
        <p className="mt-1 text-sm text-[#8b9bb4]">{description}</p>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return (
    <div className={cn("animate-pulse rounded-lg bg-[#141d2e] border border-[#1e293b]/50", className)} />
  );
}

export function ErrorBanner({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="flex items-center justify-between gap-3 rounded-xl border border-[#f43f5e]/30 bg-[#f43f5e]/10 px-4 py-3 text-sm text-[#fda4af]">
      <div className="flex items-center gap-2.5">
        <AlertCircle className="h-4 w-4 shrink-0" />
        <span>{message}</span>
      </div>
      {onRetry && (
        <Button size="sm" variant="danger" onClick={onRetry}>
          Retry
        </Button>
      )}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-[#24324a] bg-[#0f1623]/60 px-6 py-12 text-center">
      <Inbox className="mb-3 h-7 w-7 text-[#64748b]" />
      <p className="text-sm font-medium text-[#cbd5e1]">{title}</p>
      <p className="mt-1 max-w-md text-xs text-[#8b9bb4]">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}
