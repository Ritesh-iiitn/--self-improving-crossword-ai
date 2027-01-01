from __future__ import annotations

from dataclasses import dataclass
from itertools import combinations

import networkx as nx

from app.crossword.backtracking import solve_crossword_layouts
from app.crossword.grid_validator import build_intersection_graph, validate_grid_and_words
from app.crossword.numbering import assign_word_numbers
from app.schemas.puzzle_schema import GRID_SIZE, WORD_COUNT, PlacedWord


@dataclass(frozen=True)
class EvaluatedGrid:
    grid: list[str]
    placed_words: list[PlacedWord]
    quality_score: float
    intersection_count: int
    across_count: int
    down_count: int
    filled_cells: int
    graph_diameter: int
    spatial_balance: float


def score_grid_layout(grid: list[str], placed_words: list[PlacedWord]) -> EvaluatedGrid:
    """Score a *valid* crossword grid on intersections, connectivity compactness, and balance."""
    graph = build_intersection_graph(placed_words)
    intersections = graph.number_of_edges()
    across_count = sum(1 for w in placed_words if w.direction == "across")
    down_count = sum(1 for w in placed_words if w.direction == "down")
    filled = [(r, c) for r in range(GRID_SIZE) for c in range(GRID_SIZE) if grid[r][c] != "#"]
    filled_count = len(filled)

    # Spatial balance: closeness of centroid to (4, 4) + bounding-box coverage of 9x9.
    rows = [r for r, _ in filled]
    cols = [c for _, c in filled]
    mean_r = sum(rows) / filled_count
    mean_c = sum(cols) / filled_count
    center_offset = (abs(mean_r - 4.0) + abs(mean_c - 4.0)) / 8.0
    span_r = (max(rows) - min(rows) + 1) / GRID_SIZE
    span_c = (max(cols) - min(cols) + 1) / GRID_SIZE
    span_balance = 1.0 - abs(span_r - span_c)
    spatial_balance = max(0.0, min(1.0, 0.45 * (1.0 - center_offset) + 0.35 * ((span_r + span_c) / 2.0) + 0.20 * span_balance))

    # Intersection richness: 7 is minimum tree for 8 words; 10-14 is ideal.
    inter_score = max(0.0, min(1.0, (intersections - 6) / 6.0))

    # Connectivity compactness via graph diameter & average degree (and cycle bonus).
    diameter = nx.diameter(graph) if nx.is_connected(graph) else 99
    avg_degree = sum(dict(graph.degree()).values()) / max(1, len(placed_words))
    cycle_count = max(0, intersections - len(placed_words) + 1)
    compactness = max(0.0, min(1.0, (6.0 - min(diameter, 6)) / 4.0 * 0.5 + min(avg_degree / 3.0, 1.0) * 0.3 + min(cycle_count / 3.0, 1.0) * 0.2))

    # Direction balance (ideal 4A/4D).
    dir_balance = max(0.0, 1.0 - abs(across_count - down_count) / float(WORD_COUNT))

    # Penalize isolated single-letter spurs sticking far out with no crossing nearby.
    empty_penalty = 0.0
    density = filled_count / float(GRID_SIZE * GRID_SIZE)
    if density < 0.34:
        empty_penalty = (0.34 - density) * 0.5

    quality = max(
        0.0,
        min(
            1.0,
            0.34 * inter_score + 0.26 * compactness + 0.24 * spatial_balance + 0.16 * dir_balance - empty_penalty,
        ),
    )

    return EvaluatedGrid(
        grid=grid,
        placed_words=placed_words,
        quality_score=round(quality, 4),
        intersection_count=intersections,
        across_count=across_count,
        down_count=down_count,
        filled_cells=filled_count,
        graph_diameter=diameter,
        spatial_balance=round(spatial_balance, 4),
    )


def generate_best_grid(
    words: list[str],
    max_candidates: int = 12,
    max_steps: int = 50000,
    timeout_seconds: float = 15.0,
    seed: int = 42,
) -> EvaluatedGrid:
    """Generate multiple valid candidate 9x9 layouts and return the highest-scoring valid grid."""
    candidates = generate_candidate_grids(
        words=words,
        max_candidates=max_candidates,
        max_steps=max_steps,
        timeout_seconds=timeout_seconds,
        seed=seed,
    )
    if not candidates:
        raise ValueError(f"Could not construct a valid connected 9x9 crossword for words: {words}")
    return candidates[0]


def generate_candidate_grids(
    words: list[str],
    max_candidates: int = 12,
    max_steps: int = 50000,
    timeout_seconds: float = 15.0,
    seed: int = 42,
) -> list[EvaluatedGrid]:
    """Return valid candidate grids sorted descending by quality score (hard constraints first)."""
    raw_solutions = solve_crossword_layouts(
        words=words,
        max_solutions=max_candidates,
        max_steps=max_steps,
        timeout_seconds=timeout_seconds,
        seed=seed,
    )
    evaluated: list[EvaluatedGrid] = []
    for raw in raw_solutions:
        try:
            placed = assign_word_numbers(raw.grid, raw.placements)
        except ValueError:
            continue
        errors = validate_grid_and_words(raw.grid, placed, expected_word_count=len(words))
        if errors:
            continue
        evaluated.append(score_grid_layout(raw.grid, placed))

    evaluated.sort(key=lambda g: (-g.quality_score, -g.intersection_count, g.graph_diameter))
    return evaluated


def find_grid_with_pool_fallback(
    preferred_words: list[str],
    backup_pool: list[str],
    max_candidates: int = 10,
    max_steps: int = 40000,
    timeout_seconds: float = 12.0,
    seed: int = 42,
) -> tuple[EvaluatedGrid, list[str]]:
    """Try `preferred_words` first; if unplaceable, systematically swap 1-2 words from `backup_pool`."""
    candidates = generate_candidate_grids(
        preferred_words,
        max_candidates=max_candidates,
        max_steps=max_steps,
        timeout_seconds=timeout_seconds,
        seed=seed,
    )
    if candidates:
        return candidates[0], [w.upper() for w in preferred_words]

    preferred_upper = [w.strip().upper() for w in preferred_words]
    backups = [w.strip().upper() for w in backup_pool if w.strip().upper() not in set(preferred_upper)]

    # Single-word swaps (fast, preserves 7/8 of creator's chosen words).
    for drop_idx in range(len(preferred_upper) - 1, -1, -1):
        for replacement in backups[:12]:
            trial = preferred_upper[:drop_idx] + [replacement] + preferred_upper[drop_idx + 1 :]
            cands = generate_candidate_grids(
                trial,
                max_candidates=4,
                max_steps=18000,
                timeout_seconds=4.0,
                seed=seed + drop_idx,
            )
            if cands:
                return cands[0], trial

    # Two-word swaps as a deeper fallback.
    for drop_a, drop_b in list(combinations(range(len(preferred_upper)), 2))[:8]:
        for rep_a, rep_b in list(combinations(backups[:8], 2))[:6]:
            trial = list(preferred_upper)
            trial[drop_a] = rep_a
            trial[drop_b] = rep_b
            cands = generate_candidate_grids(
                trial,
                max_candidates=3,
                max_steps=15000,
                timeout_seconds=3.5,
                seed=seed + drop_a * 7 + drop_b,
            )
            if cands:
                return cands[0], trial

    raise ValueError("Unable to construct a valid connected 9x9 crossword even after pool fallback")
