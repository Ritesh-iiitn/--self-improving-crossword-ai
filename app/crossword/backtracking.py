from __future__ import annotations

import random
import time
from dataclasses import dataclass

from app.crossword.numbering import extract_canonical_runs
from app.crossword.word_placer import GRID_SIZE, CrosswordBoard, Placement


@dataclass(frozen=True)
class RawGridSolution:
    grid: list[str]
    placements: tuple[Placement, ...]
    backtrack_steps: int


def _letter_overlap_score(word: str, others: list[str]) -> float:
    w_set = set(word)
    shared = sum(len(w_set & set(o)) for o in others if o != word)
    vowels = sum(1 for ch in word if ch in "AEIOU")
    return shared + 0.5 * vowels + 0.35 * len(word)


def order_words_for_search(words: list[str], rng: random.Random, randomize: bool = False) -> list[str]:
    """Order words to maximize early connectivity and constraint pruning."""
    scored = []
    for w in words:
        score = _letter_overlap_score(w, words)
        if randomize:
            score += rng.uniform(-2.5, 2.5)
        scored.append((score, w))
    scored.sort(key=lambda item: (-item[0], -len(item[1]), item[1]))
    return [w for _, w in scored]


def solve_crossword_layouts(
    words: list[str],
    max_solutions: int = 12,
    max_steps: int = 50000,
    timeout_seconds: float = 15.0,
    seed: int = 42,
    randomize_restarts: int = 6,
) -> list[RawGridSolution]:
    """Find multiple valid, connected 9x9 crossword layouts via spanning-tree backtracking.

    Important completeness property:
    At any step after placing the first word, a word's legal intersecting placements can *grow*
    as more words enter the grid. Therefore, standard single-variable MRV branching over only
    *currently* intersecting placements is incomplete. Instead, we branch across `(word, placement)`
    pairs touching the current connected component, and prune duplicate partial layouts with a
    visited-state set (`frozenset` of placements). Every connected crossword admits a spanning-tree
    construction order, so this search is both fast and complete up to the step/time budget.
    """
    normalized = [w.strip().upper() for w in words]
    if len(set(normalized)) != len(normalized):
        raise ValueError("Input words must be unique")
    if any(len(w) < 3 or len(w) > GRID_SIZE or not w.isalpha() for w in normalized):
        raise ValueError("All words must be 3-9 uppercase ASCII letters")

    rng = random.Random(seed)
    solutions: list[RawGridSolution] = []
    seen_grids: set[tuple[str, ...]] = set()
    deadline = time.monotonic() + timeout_seconds
    total_steps = 0

    restarts = max(1, randomize_restarts)
    per_restart_limit = max(1, (max_solutions + restarts - 1) // restarts)

    for attempt in range(restarts):
        if len(solutions) >= max_solutions or time.monotonic() >= deadline or total_steps >= max_steps:
            break

        ordered = order_words_for_search(normalized, rng, randomize=(attempt > 0))
        anchor_word = ordered[attempt % len(ordered)]
        remaining_init = frozenset(normalized) - {anchor_word}
        prefer_dir = "across" if attempt % 2 == 0 else "down"

        board = CrosswordBoard(GRID_SIZE)
        visited_states: set[frozenset[tuple[str, str, int, int]]] = set()
        restart_found = 0
        restart_budget = max(4000, max_steps // restarts)
        restart_steps = 0

        def score_move(p: Placement, inter: int, placed_count: int) -> float:
            mid = (GRID_SIZE - 1) / 2.0
            across_count = sum(1 for x in board.placements if x.direction == "across")
            down_count = sum(1 for x in board.placements if x.direction == "down")
            if p.direction == "across":
                center_r, center_c = p.row, p.col + (len(p.answer) - 1) / 2.0
                dir_bonus = 0.6 if across_count <= down_count else -0.4
            else:
                center_r, center_c = p.row + (len(p.answer) - 1) / 2.0, p.col
                dir_bonus = 0.6 if down_count <= across_count else -0.4
            if placed_count == 0 and p.direction == prefer_dir:
                dir_bonus += 0.6
            dist = abs(center_r - mid) + abs(center_c - mid)
            dist_weight = 0.25 if attempt < 2 else (0.05 if attempt < 4 else -0.05)
            len_bonus = len(p.answer) * 0.22
            noise = rng.uniform(0.0, 1.4) if attempt > 0 else 0.0
            return inter * 2.8 + dir_bonus + len_bonus - dist * dist_weight + noise

        def backtrack(remaining: frozenset[str], state_key: frozenset[tuple[str, str, int, int]]) -> None:
            nonlocal total_steps, restart_steps, restart_found
            if (
                len(solutions) >= max_solutions
                or restart_found >= per_restart_limit
                or total_steps >= max_steps
                or restart_steps >= restart_budget
                or time.monotonic() >= deadline
            ):
                return

            if not remaining:
                grid = board.serialize()
                key = tuple(grid)
                if key not in seen_grids:
                    runs = extract_canonical_runs(grid)
                    expected = {(p.direction, p.row + 1, p.col + 1, p.answer) for p in board.placements}
                    if len(runs) == len(normalized) and set(runs.values()) == expected:
                        seen_grids.add(key)
                        solutions.append(
                            RawGridSolution(
                                grid=grid,
                                placements=tuple(board.placements),
                                backtrack_steps=total_steps,
                            )
                        )
                        restart_found += 1
                return

            if state_key in visited_states:
                return
            visited_states.add(state_key)

            placed_count = len(board.placements)
            moves: list[tuple[float, Placement]] = []

            if placed_count == 0:
                for placement, inter in board.candidate_placements_for(anchor_word):
                    moves.append((score_move(placement, inter, 0), placement))
                moves.sort(key=lambda item: -item[0])
                selected_moves = [p for _, p in moves[: (6 if attempt < 3 else 10)]]
            else:
                per_word_moves: dict[str, list[tuple[float, Placement]]] = {}
                for word in remaining:
                    word_cands = board.candidate_placements_for(word)
                    if word_cands:
                        scored = [(score_move(p, inter, placed_count), p) for p, inter in word_cands]
                        scored.sort(key=lambda item: -item[0])
                        per_word_moves[word] = scored
                if not per_word_moves:
                    return
                # Diversify across remaining words (round-robin top placements) so one word
                # with many vowel intersections cannot starve harder-to-place words.
                width = 20 if placed_count <= 2 else (16 if placed_count <= 5 else 12)
                selected_moves = []
                word_order = sorted(per_word_moves.keys(), key=lambda w: -per_word_moves[w][0][0])
                round_idx = 0
                while len(selected_moves) < width:
                    added = False
                    for w in word_order:
                        bucket = per_word_moves[w]
                        if round_idx < len(bucket):
                            selected_moves.append(bucket[round_idx][1])
                            added = True
                            if len(selected_moves) >= width:
                                break
                    if not added:
                        break
                    round_idx += 1

            for placement in selected_moves:
                total_steps += 1
                restart_steps += 1
                if total_steps >= max_steps or restart_steps >= restart_budget or time.monotonic() >= deadline:
                    return
                next_state = state_key | {(placement.answer, placement.direction, placement.row, placement.col)}
                if next_state in visited_states:
                    continue
                board.place(placement)
                backtrack(remaining - {placement.answer}, next_state)
                board.undo(placement)
                if (
                    len(solutions) >= max_solutions
                    or restart_found >= per_restart_limit
                    or total_steps >= max_steps
                    or restart_steps >= restart_budget
                    or time.monotonic() >= deadline
                ):
                    return

        backtrack(remaining_init, frozenset())

    return solutions
