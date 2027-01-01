"use client";

import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Background,
  Controls,
  MiniMap,
  ReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";
import { AnimatePresence, motion } from "framer-motion";
import { Play, RefreshCw, Square, Terminal, X } from "lucide-react";
import { api } from "@/lib/api";
import type { AgentInfo, BackendEvent, WorkflowState } from "@/lib/types";
import { formatDuration, formatTime } from "@/lib/utils";
import {
  Badge,
  Button,
  ErrorBanner,
  PageHeader,
  StatusDot,
  statusTone,
} from "@/components/ui/primitives";
import { AgentWorkflowNode } from "@/components/agents/workflow-node";
import { useEventStream } from "@/hooks/use-event-stream";

const NODE_TYPES = { agentNode: AgentWorkflowNode };

// Balanced two-row / three-lane layout so all 11 nodes fit cleanly with readable spacing.
const NODE_POSITIONS: Record<string, { x: number; y: number }> = {
  news_collector: { x: 40, y: 20 },
  article_extractor: { x: 40, y: 195 },
  news_classifier: { x: 40, y: 370 },
  answer_extractor: { x: 40, y: 545 },

  crossword_creator: { x: 355, y: 20 },
  clue_generator: { x: 355, y: 195 },
  grid_generator: { x: 355, y: 370 },
  grid_validator: { x: 355, y: 545 },

  player_agent: { x: 670, y: 110 },
  performance_evaluator: { x: 670, y: 310 },
  optimizer: { x: 670, y: 510 },
};

const EDGE_DEFS: Array<[string, string]> = [
  ["news_collector", "article_extractor"],
  ["article_extractor", "news_classifier"],
  ["news_classifier", "answer_extractor"],
  ["answer_extractor", "crossword_creator"],
  ["crossword_creator", "clue_generator"],
  ["clue_generator", "grid_generator"],
  ["grid_generator", "grid_validator"],
  ["grid_validator", "player_agent"],
  ["player_agent", "performance_evaluator"],
  ["performance_evaluator", "optimizer"],
];

export default function AgentWorkspacePage() {
  const [agents, setAgents] = useState<AgentInfo[]>([]);
  const [workflow, setWorkflow] = useState<WorkflowState | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedDetail, setSelectedDetail] = useState<AgentInfo | null>(null);
  const [sourceMode, setSourceMode] = useState<"fixture" | "live">("fixture");
  const [llmProvider, setLlmProvider] = useState<"groq" | "gemini" | "heuristic">("heuristic");
  const [mode, setMode] = useState<"train" | "single" | "evaluate">("train");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const loadStatus = useCallback(async () => {
    try {
      const res = await api.agents();
      setAgents(res.agents);
      setWorkflow(res.workflow);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load agents");
    }
  }, []);

  useEffect(() => {
    loadStatus();
  }, [loadStatus]);

  const loadDetail = useCallback(async (id: string) => {
    try {
      const res = await api.agentDetail(id);
      setSelectedDetail(res);
    } catch {
      // ignore transient error
    }
  }, []);

  useEffect(() => {
    if (selectedId) loadDetail(selectedId);
  }, [selectedId, loadDetail]);

  const handleEvent = useCallback(
    (_evt: BackendEvent) => {
      loadStatus();
      if (selectedId) loadDetail(selectedId);
    },
    [loadStatus, loadDetail, selectedId]
  );
  useEventStream(handleEvent);

  const nodes: Node[] = useMemo(
    () =>
      agents.map((agent) => ({
        id: agent.id,
        type: "agentNode",
        position: NODE_POSITIONS[agent.id] || { x: 0, y: 0 },
        data: { agent, selected: agent.id === selectedId },
      })),
    [agents, selectedId]
  );

  const edges: Edge[] = useMemo(() => {
    const byId = Object.fromEntries(agents.map((a) => [a.id, a]));
    return EDGE_DEFS.map(([source, target]) => {
      const src = byId[source];
      const tgt = byId[target];
      const activeFlow = tgt?.status === "running" || (src?.status === "completed" && tgt?.status === "queued");
      const done = src?.status === "completed" && tgt?.status === "completed";
      return {
        id: `${source}-${target}`,
        source,
        target,
        type: "smoothstep",
        animated: activeFlow,
        style: {
          stroke: activeFlow ? "#3b82f6" : done ? "#10b981" : "#24324a",
          strokeWidth: activeFlow ? 2.2 : 1.5,
        },
      };
    });
  }, [agents]);

  const handleStart = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.startWorkflow({
        mode,
        rounds: 5,
        source_mode: sourceMode,
        llm_provider: llmProvider,
      });
      await loadStatus();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start workflow");
    } finally {
      setBusy(false);
    }
  };

  const handleStop = async () => {
    try {
      await api.stopWorkflow();
      await loadStatus();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to stop workflow");
    }
  };

  const isRunning = workflow?.status === "running";

  return (
    <div className="space-y-4">
      <PageHeader
        title="Agent Workspace"
        description="Interactive React Flow observability graph for all 11 backend stages. Click any node to inspect inputs, outputs, and execution logs."
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <select
              value={mode}
              onChange={(e) => setMode(e.target.value as "train" | "single" | "evaluate")}
              className="h-8 rounded-lg border border-[#1e293b] bg-[#0f1623] px-2.5 text-xs text-[#e6edf7] outline-none"
            >
              <option value="train">5-Round Training</option>
              <option value="single">Single Puzzle</option>
              <option value="evaluate">3-Date Evaluation</option>
            </select>
            <select
              value={sourceMode}
              onChange={(e) => setSourceMode(e.target.value as "fixture" | "live")}
              className="h-8 rounded-lg border border-[#1e293b] bg-[#0f1623] px-2.5 text-xs text-[#e6edf7] outline-none"
            >
              <option value="fixture">Offline Fixture</option>
              <option value="live">Live GDELT / RSS</option>
            </select>
            <select
              value={llmProvider}
              onChange={(e) => setLlmProvider(e.target.value as "groq" | "gemini" | "heuristic")}
              className="h-8 rounded-lg border border-[#1e293b] bg-[#0f1623] px-2.5 text-xs text-[#e6edf7] outline-none"
            >
              <option value="heuristic">Heuristic (Fast)</option>
              <option value="groq">Groq LLM</option>
              <option value="gemini">Gemini LLM</option>
            </select>
            <Button size="sm" onClick={handleStart} disabled={busy || isRunning}>
              <Play className="h-3.5 w-3.5" />
              Start Workflow
            </Button>
            <Button size="sm" variant="danger" onClick={handleStop} disabled={!isRunning}>
              <Square className="h-3.5 w-3.5" />
              Stop
            </Button>
            <Button size="sm" variant="secondary" onClick={loadStatus}>
              <RefreshCw className="h-3.5 w-3.5" />
            </Button>
          </div>
        }
      />

      {error && <ErrorBanner message={error} onRetry={loadStatus} />}

      {/* Live status bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#1e293b] bg-[#0f1623] px-4 py-2.5 text-xs">
        <div className="flex items-center gap-3">
          <Badge tone={statusTone(workflow?.status || "idle")}>
            <StatusDot status={workflow?.status || "idle"} />
            {workflow?.status || "idle"}
          </Badge>
          <span className="text-[#cbd5e1]">{workflow?.message || "Ready"}</span>
        </div>
        <div className="flex items-center gap-4 font-mono text-[11px] text-[#8b9bb4]">
          <span>
            Round: {workflow?.current_round ?? 0}/{workflow?.total_rounds ?? 0}
          </span>
          <span>Provider: {workflow?.active_provider || "—"}</span>
          <span>Model: {workflow?.active_model || "—"}</span>
        </div>
      </div>

      {/* Flow Canvas + Right Details Drawer */}
      <div className="relative h-[680px] w-full overflow-hidden rounded-xl border border-[#1e293b] bg-[#090d16]">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          nodeTypes={NODE_TYPES}
          onNodeClick={(_e, node) => setSelectedId(node.id)}
          fitView
          fitViewOptions={{ padding: 0.16 }}
          minZoom={0.5}
          maxZoom={1.5}
        >
          <Background color="#1a2438" gap={22} size={1} />
          <Controls />
          <MiniMap
            nodeColor={(n) => {
              const st = (n.data?.agent as AgentInfo | undefined)?.status;
              if (st === "running") return "#3b82f6";
              if (st === "completed") return "#10b981";
              if (st === "failed") return "#f43f5e";
              return "#334155";
            }}
            maskColor="rgba(9,13,22,0.75)"
          />
        </ReactFlow>

        <AnimatePresence>
          {selectedId && selectedDetail && (
            <motion.aside
              initial={{ x: 380, opacity: 0 }}
              animate={{ x: 0, opacity: 1 }}
              exit={{ x: 380, opacity: 0 }}
              transition={{ duration: 0.18 }}
              className="absolute right-0 top-0 z-20 flex h-full w-full max-w-[380px] flex-col border-l border-[#1e293b] bg-[#0c1220]/95 backdrop-blur-md"
            >
              <div className="flex items-start justify-between border-b border-[#1e293b] px-4 py-3.5">
                <div>
                  <div className="flex items-center gap-2">
                    <h3 className="text-sm font-semibold text-[#f1f5f9]">{selectedDetail.name}</h3>
                    <Badge tone={statusTone(selectedDetail.status)}>{selectedDetail.status}</Badge>
                  </div>
                  <p className="mt-1 text-xs text-[#8b9bb4]">{selectedDetail.description}</p>
                </div>
                <button
                  onClick={() => setSelectedId(null)}
                  className="rounded-md p-1 text-[#64748b] hover:bg-[#141d2e] hover:text-[#e6edf7] cursor-pointer"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              <div className="flex-1 space-y-4 overflow-y-auto p-4 text-xs">
                <div className="grid grid-cols-2 gap-2">
                  <div className="rounded-lg border border-[#1e293b] bg-[#090d16] p-2.5">
                    <div className="text-[10px] uppercase tracking-wider text-[#64748b]">Duration</div>
                    <div className="mt-1 font-mono text-sm text-[#e6edf7]">
                      {formatDuration(selectedDetail.duration_ms)}
                    </div>
                  </div>
                  <div className="rounded-lg border border-[#1e293b] bg-[#090d16] p-2.5">
                    <div className="text-[10px] uppercase tracking-wider text-[#64748b]">Executions</div>
                    <div className="mt-1 font-mono text-sm text-[#e6edf7]">
                      {selectedDetail.executions_count}
                    </div>
                  </div>
                  <div className="rounded-lg border border-[#1e293b] bg-[#090d16] p-2.5">
                    <div className="text-[10px] uppercase tracking-wider text-[#64748b]">Model</div>
                    <div className="mt-1 truncate font-mono text-[11px] text-[#a78bfa]">
                      {selectedDetail.model_used || "Deterministic"}
                    </div>
                  </div>
                  <div className="rounded-lg border border-[#1e293b] bg-[#090d16] p-2.5">
                    <div className="text-[10px] uppercase tracking-wider text-[#64748b]">Timestamp</div>
                    <div className="mt-1 font-mono text-[11px] text-[#cbd5e1]">
                      {formatTime(selectedDetail.completed_at || selectedDetail.started_at)}
                    </div>
                  </div>
                </div>

                <div>
                  <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-[#64748b]">
                    Current Task
                  </div>
                  <div className="rounded-lg border border-[#1e293b] bg-[#090d16] p-2.5 text-[#cbd5e1]">
                    {selectedDetail.current_task}
                  </div>
                </div>

                <div>
                  <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-[#64748b]">
                    Input Data
                  </div>
                  <pre className="max-h-36 overflow-auto rounded-lg border border-[#1e293b] bg-[#090d16] p-2.5 font-mono text-[11px] text-[#93c5fd]">
                    {selectedDetail.input_summary
                      ? JSON.stringify(selectedDetail.input_summary, null, 2)
                      : "No input captured yet"}
                  </pre>
                </div>

                <div>
                  <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-[#64748b]">
                    Output Data
                  </div>
                  <pre className="max-h-40 overflow-auto rounded-lg border border-[#1e293b] bg-[#090d16] p-2.5 font-mono text-[11px] text-[#6ee7b7]">
                    {selectedDetail.output_summary
                      ? JSON.stringify(selectedDetail.output_summary, null, 2)
                      : "No output captured yet"}
                  </pre>
                </div>

                {selectedDetail.errors.length > 0 && (
                  <div>
                    <div className="mb-1 text-[10px] font-semibold uppercase tracking-wider text-[#fb7185]">
                      Errors
                    </div>
                    <div className="space-y-1">
                      {selectedDetail.errors.map((err, i) => (
                        <div
                          key={i}
                          className="rounded-lg border border-[#f43f5e]/30 bg-[#f43f5e]/10 p-2 font-mono text-[11px] text-[#fda4af]"
                        >
                          {err}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                <div>
                  <div className="mb-1 flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-wider text-[#64748b]">
                    <Terminal className="h-3 w-3" />
                    Execution Logs
                  </div>
                  <div className="max-h-48 space-y-1 overflow-y-auto rounded-lg border border-[#1e293b] bg-[#090d16] p-2.5 font-mono text-[10px]">
                    {!selectedDetail.logs?.length ? (
                      <div className="text-[#475569]">No logs recorded in this session yet.</div>
                    ) : (
                      selectedDetail.logs.map((log, i) => (
                        <div key={i} className="leading-relaxed">
                          <span className="text-[#475569]">{formatTime(log.timestamp)} </span>
                          <span
                            className={
                              log.level === "ERROR" ? "text-[#fb7185]" : "text-[#60a5fa]"
                            }
                          >
                            [{log.level}]
                          </span>{" "}
                          <span className="text-[#cbd5e1]">{log.message}</span>
                        </div>
                      ))
                    )}
                  </div>
                </div>
              </div>
            </motion.aside>
          )}
        </AnimatePresence>
      </div>
    </div>
  );
}
