"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  BarChart3,
  Bell,
  ChevronLeft,
  ChevronRight,
  Cpu,
  Grid3x3,
  LayoutDashboard,
  Menu,
  Newspaper,
  Settings,
  ShieldCheck,
  TrendingUp,
  Users,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import { cn } from "@/lib/utils";
import { Badge, StatusDot } from "@/components/ui/primitives";
import { useEventStream } from "@/hooks/use-event-stream";

const NAV_ITEMS = [
  { href: "/", label: "Overview", icon: LayoutDashboard },
  { href: "/agents", label: "Agent Workspace", icon: Cpu },
  { href: "/studio", label: "Crossword Studio", icon: Grid3x3 },
  { href: "/simulation", label: "Player Simulation", icon: Users },
  { href: "/training", label: "Training & Optimization", icon: TrendingUp },
  { href: "/analytics", label: "Analytics", icon: BarChart3 },
  { href: "/evaluation", label: "Evaluation", icon: ShieldCheck },
  { href: "/news", label: "News Sources", icon: Newspaper },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [health, setHealth] = useState<{
    status: string;
    llm_provider: string;
    active_model: string;
    workflow_status: string;
  } | null>(null);
  const { connection, lastEvent } = useEventStream();

  useEffect(() => {
    let active = true;
    const load = () => {
      api
        .health()
        .then((res) => active && setHealth(res))
        .catch(() => active && setHealth(null));
    };
    load();
    const id = setInterval(load, 10000);
    return () => {
      active = false;
      clearInterval(id);
    };
  }, [lastEvent]);

  const backendOnline = Boolean(health?.status === "ok");

  const sidebarContent = (
    <div className="flex h-full flex-col">
      <div className="flex h-14 items-center justify-between border-b border-[#1e293b] px-3.5">
        <Link href="/" className="flex items-center gap-2.5 overflow-hidden">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#3b82f6]/15 border border-[#3b82f6]/35 text-[#60a5fa]">
            <Grid3x3 className="h-4 w-4" />
          </div>
          {!collapsed && (
            <div className="min-w-0">
              <div className="truncate text-sm font-semibold tracking-tight text-[#f1f5f9]">
                Crossword AI
              </div>
              <div className="truncate text-[10px] font-medium uppercase tracking-wider text-[#64748b]">
                Agent Console
              </div>
            </div>
          )}
        </Link>
        <button
          onClick={() => setCollapsed((c) => !c)}
          className="hidden lg:flex h-6 w-6 items-center justify-center rounded-md text-[#64748b] hover:bg-[#141d2e] hover:text-[#e6edf7] transition-colors cursor-pointer"
          aria-label="Toggle sidebar"
        >
          {collapsed ? <ChevronRight className="h-3.5 w-3.5" /> : <ChevronLeft className="h-3.5 w-3.5" />}
        </button>
        <button
          onClick={() => setMobileOpen(false)}
          className="flex lg:hidden h-7 w-7 items-center justify-center rounded-md text-[#8b9bb4] hover:bg-[#141d2e]"
          aria-label="Close navigation"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-2.5 py-3">
        {NAV_ITEMS.map(({ href, label, icon: Icon }) => {
          const active = href === "/" ? pathname === "/" : pathname.startsWith(href);
          return (
            <Link
              key={href}
              href={href}
              onClick={() => setMobileOpen(false)}
              title={collapsed ? label : undefined}
              className={cn(
                "group flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium transition-all",
                active
                  ? "bg-[#3b82f6]/12 text-[#f1f5f9] border border-[#3b82f6]/25"
                  : "text-[#8b9bb4] hover:bg-[#141d2e] hover:text-[#e6edf7] border border-transparent"
              )}
            >
              <Icon
                className={cn(
                  "h-4 w-4 shrink-0 transition-colors",
                  active ? "text-[#60a5fa]" : "text-[#64748b] group-hover:text-[#cbd5e1]"
                )}
              />
              {!collapsed && <span className="truncate">{label}</span>}
            </Link>
          );
        })}
      </nav>

      <div className="border-t border-[#1e293b] p-3">
        {!collapsed ? (
          <div className="rounded-lg border border-[#1e293b] bg-[#090d16] p-2.5">
            <div className="flex items-center justify-between text-[11px] text-[#8b9bb4]">
              <span className="flex items-center gap-1.5">
                <Activity className="h-3 w-3 text-[#06b6d4]" />
                Event Stream
              </span>
              <span className="capitalize font-medium text-[#cbd5e1]">{connection}</span>
            </div>
            <div className="mt-1.5 truncate font-mono text-[10px] text-[#64748b]">
              {health?.active_model || "Connecting backend..."}
            </div>
          </div>
        ) : (
          <div className="flex justify-center">
            <StatusDot status={connection === "connected" ? "ok" : "failed"} />
          </div>
        )}
      </div>
    </div>
  );

  return (
    <div className="flex h-screen w-full overflow-hidden bg-[#090d16]">
      {/* Desktop collapsible sidebar */}
      <aside
        className={cn(
          "hidden lg:flex shrink-0 flex-col border-r border-[#1e293b] bg-[#0c1220] transition-[width] duration-200",
          collapsed ? "w-16" : "w-60"
        )}
      >
        {sidebarContent}
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-black/60" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-10 flex w-64 flex-col border-r border-[#1e293b] bg-[#0c1220]">
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Main area */}
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        {/* Top bar */}
        <header className="flex h-14 shrink-0 items-center justify-between border-b border-[#1e293b] bg-[#0c1220]/85 px-4 backdrop-blur-md lg:px-6">
          <div className="flex items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              className="flex lg:hidden h-8 w-8 items-center justify-center rounded-lg border border-[#1e293b] text-[#8b9bb4] hover:text-[#e6edf7]"
              aria-label="Open menu"
            >
              <Menu className="h-4 w-4" />
            </button>
            <div className="flex items-center gap-2">
              <span className="text-sm font-semibold text-[#f1f5f9]">Crossword AI</span>
              <span className="hidden sm:inline text-[#334155]">/</span>
              <Badge tone={health?.workflow_status === "running" ? "blue" : "emerald"} className="hidden sm:inline-flex">
                <StatusDot status={health?.workflow_status || "idle"} />
                {health?.workflow_status === "running" ? "Pipeline Running" : "System Ready"}
              </Badge>
            </div>
          </div>

          <div className="flex items-center gap-2.5">
            <Badge tone={backendOnline ? "emerald" : "rose"} className="hidden md:inline-flex">
              <StatusDot status={backendOnline ? "ok" : "failed"} />
              {backendOnline ? "FastAPI Connected" : "Backend Offline"}
            </Badge>
            {health?.llm_provider && (
              <Badge tone="violet" className="hidden sm:inline-flex font-mono uppercase">
                {health.llm_provider}
              </Badge>
            )}
            <button
              className="relative flex h-8 w-8 items-center justify-center rounded-lg border border-[#1e293b] bg-[#0f1623] text-[#8b9bb4] hover:text-[#e6edf7] transition-colors cursor-pointer"
              title="Notifications"
            >
              <Bell className="h-3.5 w-3.5" />
              {lastEvent && (
                <span className="absolute right-1.5 top-1.5 h-1.5 w-1.5 rounded-full bg-[#3b82f6]" />
              )}
            </button>
            <div
              className="flex h-8 w-8 items-center justify-center rounded-full border border-[#2d3b52] bg-[#141d2e] text-xs font-semibold text-[#cbd5e1]"
              title="Reviewer Profile"
            >
              RS
            </div>
          </div>
        </header>

        {/* Scrollable page body */}
        <main className="flex-1 overflow-y-auto px-4 py-6 lg:px-7">
          <div className="mx-auto max-w-[1440px]">{children}</div>
        </main>
      </div>
    </div>
  );
}
