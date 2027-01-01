"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2,
  Download,
  ExternalLink,
  Eye,
  EyeOff,
  Loader2,
  Sparkles,
  XCircle,
} from "lucide-react";
import { api } from "@/lib/api";
import type { PuzzleDetailResponse, PuzzleSummary } from "@/lib/types";
import { cn, topicLabel } from "@/lib/utils";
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
import { CrosswordGrid } from "@/components/studio/crossword-grid";

export default function CrosswordStudioPage() {
  const [puzzles, setPuzzles] = useState<PuzzleSummary[]>([]);
  const [selectedPuzzleId, setSelectedPuzzleId] = useState<string>("");
  const [detail, setDetail] = useState<PuzzleDetailResponse | null>(null);
  const [selectedWordId, setSelectedWordId] = useState<string | null>(null);
  const [showSolution, setShowSolution] = useState(true);
  const [newsDate, setNewsDate] = useState("2026-12-20");
  const [sourceMode, setSourceMode] = useState<"fixture" | "live">("fixture");
  const [articleCount, setArticleCount] = useState(40);
  const [llmProvider, setLlmProvider] = useState<"groq" | "gemini" | "heuristic">("heuristic");
  const [generating, setGenerating] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [topicDist, setTopicDist] = useState<Record<string, number> | null>(null);

  const loadList = useCallback(async (pickId?: string) => {
    try {
      const res = await api.puzzles();
      setPuzzles(res.puzzles);
      const next = pickId || selectedPuzzleId || res.puzzles[0]?.puzzle_id || "";
      if (next) setSelectedPuzzleId(next);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load puzzles");
    } finally {
      setLoading(false);
    }
  }, [selectedPuzzleId]);

  useEffect(() => {
    loadList();
  }, [loadList]);

  useEffect(() => {
    if (!selectedPuzzleId) return;
    api
      .puzzleDetail(selectedPuzzleId, true)
      .then((res) => {
        setDetail(res);
        setSelectedWordId(res.puzzle.words[0]?.id || null);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to fetch puzzle"));
  }, [selectedPuzzleId]);

  const handleGenerate = async () => {
    setGenerating(true);
    setError(null);
    try {
      const res = await api.generatePuzzle({
        news_date: newsDate,
        source_mode: sourceMode,
        article_count: articleCount,
        llm_provider: llmProvider,
      });
      setTopicDist(res.topic_distribution);
      await loadList(res.puzzle.puzzle_id);
      setSelectedPuzzleId(res.puzzle.puzzle_id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Puzzle generation failed");
    } finally {
      setGenerating(false);
    }
  };

  const words = detail?.puzzle.words || [];
  const across = words.filter((w) => w.direction === "across");
  const down = words.filter((w) => w.direction === "down");
  const activeWord = words.find((w) => w.id === selectedWordId) || null;

  return (
    <div className="space-y-5">
      <PageHeader
        title="Crossword Studio"
        description="Inspect, generate, and authoritatively validate 9×9 news crosswords with exact source provenance."
        actions={
          selectedPuzzleId && (
            <>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setShowSolution((s) => !s)}
              >
                {showSolution ? <EyeOff className="h-3.5 w-3.5" /> : <Eye className="h-3.5 w-3.5" />}
                {showSolution ? "Hide Solution" : "Show Solution (Creator)"}
              </Button>
              <a href={api.puzzleDownloadUrl(selectedPuzzleId)}>
                <Button variant="secondary" size="sm">
                  <Download className="h-3.5 w-3.5" />
                  Export JSON
                </Button>
              </a>
            </>
          )
        }
      />

      {error && <ErrorBanner message={error} onRetry={() => loadList()} />}

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        {/* Left panel: controls */}
        <Card className="xl:col-span-3">
          <CardHeader>
            <CardTitle>Generator Controls</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3.5 text-xs">
            <div>
              <label className="mb-1 block text-[#8b9bb4]">Inspect Existing Puzzle</label>
              <select
                value={selectedPuzzleId}
                onChange={(e) => setSelectedPuzzleId(e.target.value)}
                className="h-9 w-full rounded-lg border border-[#1e293b] bg-[#090d16] px-2.5 text-xs text-[#e6edf7] outline-none"
              >
                {puzzles.map((p) => (
                  <option key={p.puzzle_id} value={p.puzzle_id}>
                    {p.puzzle_id} ({p.news_date}) — {p.kind}
                  </option>
                ))}
              </select>
            </div>

            <div className="border-t border-[#1e293b] pt-3">
              <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-[#64748b]">
                Generate New Puzzle
              </div>
              <div className="space-y-3">
                <div>
                  <label className="mb-1 block text-[#8b9bb4]">News Date</label>
                  <input
                    type="date"
                    value={newsDate}
                    onChange={(e) => setNewsDate(e.target.value)}
                    className="h-9 w-full rounded-lg border border-[#1e293b] bg-[#090d16] px-2.5 text-xs text-[#e6edf7] outline-none"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-[#8b9bb4]">News Source</label>
                  <select
                    value={sourceMode}
                    onChange={(e) => setSourceMode(e.target.value as "fixture" | "live")}
                    className="h-9 w-full rounded-lg border border-[#1e293b] bg-[#090d16] px-2.5 text-xs text-[#e6edf7] outline-none"
                  >
                    <option value="fixture">Offline Fixture (Test Dates)</option>
                    <option value="live">Live GDELT / RSS</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-[#8b9bb4]">LLM Provider</label>
                  <select
                    value={llmProvider}
                    onChange={(e) => setLlmProvider(e.target.value as "groq" | "gemini" | "heuristic")}
                    className="h-9 w-full rounded-lg border border-[#1e293b] bg-[#090d16] px-2.5 text-xs text-[#e6edf7] outline-none"
                  >
                    <option value="heuristic">Heuristic (Instant)</option>
                    <option value="groq">Groq (openai/gpt-oss-120b)</option>
                    <option value="gemini">Gemini</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 flex justify-between text-[#8b9bb4]">
                    <span>Article Count</span>
                    <span className="font-mono text-[#e6edf7]">{articleCount}</span>
                  </label>
                  <input
                    type="range"
                    min={12}
                    max={80}
                    value={articleCount}
                    onChange={(e) => setArticleCount(Number(e.target.value))}
                    className="w-full accent-[#3b82f6]"
                  />
                </div>
                <Button
                  className="w-full"
                  onClick={handleGenerate}
                  disabled={generating}
                >
                  {generating ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Sparkles className="h-3.5 w-3.5" />
                  )}
                  {generating ? "Constructing..." : "Generate Crossword"}
                </Button>
              </div>
            </div>

            {topicDist && (
              <div className="border-t border-[#1e293b] pt-3">
                <div className="mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-[#64748b]">
                  Last Topic Distribution
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {Object.entries(topicDist).map(([t, count]) => (
                    <Badge key={t} tone="cyan">
                      {t}: {count}
                    </Badge>
                  ))}
                </div>
              </div>
            )}

            {/* Validation checks */}
            {detail && (
              <div className="border-t border-[#1e293b] pt-3">
                <div className="mb-2 flex items-center justify-between">
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-[#64748b]">
                    Validation (check_puzzle.py)
                  </span>
                  <Badge tone={detail.validation.passed ? "emerald" : "rose"}>
                    {detail.validation.passed ? "PASS" : "FAIL"}
                  </Badge>
                </div>
                <div className="space-y-1.5">
                  {detail.validation.checks.map((chk) => (
                    <div key={chk.name} className="flex items-center justify-between text-[11px]">
                      <span className="text-[#94a3b8]">{chk.name}</span>
                      {chk.passed ? (
                        <CheckCircle2 className="h-3.5 w-3.5 shrink-0 text-[#10b981]" />
                      ) : (
                        <XCircle className="h-3.5 w-3.5 shrink-0 text-[#f43f5e]" />
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Center panel: 9x9 interactive grid */}
        <Card className="flex flex-col xl:col-span-5">
          <CardHeader>
            <div>
              <CardTitle>
                {detail ? `${detail.puzzle.puzzle_id}` : "9×9 Crossword Grid"}
              </CardTitle>
              <p className="text-[11px] text-[#8b9bb4]">
                {detail ? `News Date: ${detail.puzzle.news_date}` : "Select or generate a puzzle"}
              </p>
            </div>
            <Badge tone={showSolution ? "violet" : "cyan"}>
              {showSolution ? "Creator Solution View" : "Player-Safe Blank View"}
            </Badge>
          </CardHeader>
          <CardContent className="flex flex-1 flex-col items-center justify-center gap-4">
            {loading ? (
              <Skeleton className="h-96 w-96" />
            ) : !detail ? (
              <EmptyState
                title="No puzzle selected"
                description="Generate a new 9×9 crossword or choose an existing validated puzzle on the left."
              />
            ) : (
              <>
                <CrosswordGrid
                  grid={detail.puzzle.grid}
                  words={detail.puzzle.words}
                  showSolution={showSolution}
                  selectedWordId={selectedWordId}
                  onSelectWord={setSelectedWordId}
                />
                {activeWord && (
                  <div className="w-full rounded-lg border border-[#3b82f6]/30 bg-[#3b82f6]/8 p-3 text-xs">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-semibold text-[#60a5fa]">
                        {activeWord.id} ({activeWord.direction.toUpperCase()})
                      </span>
                      <div className="flex items-center gap-1.5">
                        <Badge tone="cyan">{topicLabel(activeWord.topic)}</Badge>
                        {showSolution && activeWord.answer && (
                          <Badge tone="violet" className="font-mono">
                            {activeWord.answer}
                          </Badge>
                        )}
                      </div>
                    </div>
                    <p className="mt-1.5 text-[#e6edf7]">{activeWord.clue}</p>
                    {activeWord.source && (
                      <div className="mt-2 flex items-center justify-between gap-2 border-t border-[#1e293b] pt-2 text-[11px] text-[#8b9bb4]">
                        <span className="truncate">{activeWord.source.title}</span>
                        <a
                          href={activeWord.source.url}
                          target="_blank"
                          rel="noreferrer"
                          className="inline-flex shrink-0 items-center gap-1 text-[#60a5fa] hover:underline"
                        >
                          Source <ExternalLink className="h-3 w-3" />
                        </a>
                      </div>
                    )}
                  </div>
                )}
              </>
            )}
          </CardContent>
        </Card>

        {/* Right panel: Across / Down Clues */}
        <Card className="xl:col-span-4">
          <CardHeader>
            <CardTitle>Clues & Provenance</CardTitle>
            <span className="font-mono text-[11px] text-[#64748b]">{words.length} words</span>
          </CardHeader>
          <CardContent className="max-h-[580px] space-y-4 overflow-y-auto text-xs">
            {[
              { label: "Across", list: across },
              { label: "Down", list: down },
            ].map(({ label, list }) => (
              <div key={label}>
                <div className="mb-2 text-[10px] font-semibold uppercase tracking-wider text-[#64748b]">
                  {label} ({list.length})
                </div>
                <div className="space-y-2">
                  {list.map((w) => {
                    const active = w.id === selectedWordId;
                    return (
                      <button
                        key={w.id}
                        type="button"
                        onClick={() => setSelectedWordId(w.id)}
                        className={cn(
                          "w-full rounded-lg border p-2.5 text-left transition-all cursor-pointer",
                          active
                            ? "border-[#3b82f6] bg-[#3b82f6]/10"
                            : "border-[#1e293b] bg-[#0b101b] hover:border-[#2d3b52]"
                        )}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono font-semibold text-[#f1f5f9]">
                            {w.id}
                            <span className="ml-1.5 text-[10px] font-normal text-[#64748b]">
                              ({w.answer ? w.answer.length : w.length} letters)
                            </span>
                          </span>
                          <Badge tone="neutral">{topicLabel(w.topic)}</Badge>
                        </div>
                        <p className="mt-1 leading-snug text-[#cbd5e1]">{w.clue}</p>
                        {showSolution && w.answer && (
                          <div className="mt-1.5 font-mono text-[11px] text-[#a78bfa]">
                            Answer: {w.answer}
                          </div>
                        )}
                      </button>
                    );
                  })}
                </div>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
