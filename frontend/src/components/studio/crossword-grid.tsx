"use client";

import React, { useMemo } from "react";
import type { PuzzleWord } from "@/lib/types";
import { cn } from "@/lib/utils";

export function CrosswordGrid({
  grid,
  words,
  showSolution = true,
  selectedWordId,
  onSelectWord,
}: {
  grid: string[];
  words: PuzzleWord[];
  showSolution?: boolean;
  selectedWordId?: string | null;
  onSelectWord?: (wordId: string) => void;
}) {
  // Map cell (r, c) -> clue number & membership
  const { numbers, wordCells, activeCells } = useMemo(() => {
    const nums: Record<string, string> = {};
    const cells: Record<string, string[]> = {};
    const active = new Set<string>();

    for (const w of words) {
      const startKey = `${w.row - 1}-${w.col - 1}`;
      nums[startKey] = w.id.slice(0, -1);
      const len = w.answer ? w.answer.length : w.length || 0;
      const dr = w.direction === "down" ? 1 : 0;
      const dc = w.direction === "across" ? 1 : 0;
      for (let i = 0; i < len; i++) {
        const key = `${w.row - 1 + i * dr}-${w.col - 1 + i * dc}`;
        if (!cells[key]) cells[key] = [];
        cells[key].push(w.id);
        if (w.id === selectedWordId) active.add(key);
      }
    }
    return { numbers: nums, wordCells: cells, activeCells: active };
  }, [words, selectedWordId]);

  const handleCellClick = (r: number, c: number) => {
    const owners = wordCells[`${r}-${c}`];
    if (!owners?.length || !onSelectWord) return;
    if (owners.length > 1 && selectedWordId === owners[0]) {
      onSelectWord(owners[1]);
    } else {
      onSelectWord(owners[0]);
    }
  };

  return (
    <div className="inline-grid grid-cols-9 gap-1 rounded-xl border border-[#1e293b] bg-[#090d16] p-3">
      {grid.map((rowStr, r) =>
        rowStr.split("").map((ch, c) => {
          const isBlock = ch === "#";
          const key = `${r}-${c}`;
          const num = numbers[key];
          const isActive = activeCells.has(key);
          const owners = wordCells[key] || [];
          const isIntersection = owners.length > 1;

          return (
            <button
              key={key}
              type="button"
              disabled={isBlock}
              onClick={() => handleCellClick(r, c)}
              className={cn(
                "relative flex h-9 w-9 sm:h-11 sm:w-11 items-center justify-center rounded-md border font-mono text-sm sm:text-base font-semibold transition-all",
                isBlock
                  ? "border-[#0f1623] bg-[#060910] cursor-default"
                  : isActive
                  ? "border-[#3b82f6] bg-[#3b82f6]/25 text-[#f8fafc] shadow-[0_0_12px_rgba(59,130,246,0.28)] cursor-pointer"
                  : isIntersection
                  ? "border-[#2d3b52] bg-[#162136] text-[#e6edf7] hover:border-[#60a5fa] cursor-pointer"
                  : "border-[#223047] bg-[#11192a] text-[#e6edf7] hover:border-[#3b82f6]/60 cursor-pointer"
              )}
            >
              {!isBlock && num && (
                <span className="absolute left-1 top-0.5 font-sans text-[9px] font-medium leading-none text-[#8b9bb4]">
                  {num}
                </span>
              )}
              {!isBlock && showSolution ? ch.trim() : ""}
            </button>
          );
        })
      )}
    </div>
  );
}
