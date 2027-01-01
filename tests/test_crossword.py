from __future__ import annotations

import json
from pathlib import Path

import networkx as nx
import pytest

from app.crossword.grid_generator import (
    find_grid_with_pool_fallback,
    generate_candidate_grids,
    score_grid_layout,
)
from app.crossword.grid_validator import (
    build_intersection_graph,
    clue_leaks_answer,
    validate_grid_and_words,
    validate_puzzle_export,
)
from app.crossword.numbering import extract_canonical_runs
from app.crossword.word_placer import CrosswordBoard, Placement
from app.schemas.puzzle_schema import PlacedWord, PuzzleExport
from app.storage.json_exporter import run_authoritative_check

SAMPLE_PATH = Path(__file__).resolve().parents[1] / "sample_puzzle.json"


def test_sample_puzzle_passes_internal_and_authoritative_validators() -> None:
    data = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
    puzzle = PuzzleExport.model_validate(data)
    assert validate_puzzle_export(puzzle) == []
    assert run_authoritative_check(data) == []


def test_generator_builds_valid_connected_9x9_grid_for_sample_words() -> None:
    words = ["TRAILER", "WICKET", "ALBUM", "BUDGET", "MEDAL", "MERGER", "ACTOR", "SINGER"]
    candidates = generate_candidate_grids(words, max_candidates=6, seed=42)
    assert len(candidates) >= 1
    best = candidates[0]
    assert len(best.grid) == 9
    assert all(len(row) == 9 for row in best.grid)
    assert len(best.placed_words) == 8
    assert len({w.answer for w in best.placed_words}) == 8
    assert validate_grid_and_words(best.grid, best.placed_words) == []

    graph = build_intersection_graph(best.placed_words)
    assert len(graph.nodes) == 8
    assert nx.is_connected(graph)


def test_canonical_numbering_matches_check_puzzle() -> None:
    data = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
    runs = extract_canonical_runs(data["grid"])
    expected = {w["id"]: (w["direction"], w["row"], w["col"], w["answer"]) for w in data["words"]}
    assert runs == expected


def test_word_placer_blocks_adjacent_parallel_runs_and_collisions() -> None:
    board = CrosswordBoard(9)
    ok, _ = board.can_place("ALBUM", 2, 2, "across", require_intersection=False)
    assert ok
    board.place(Placement("ALBUM", "across", 2, 2))

    # Directly adjacent parallel row should be rejected.
    adj_ok, _ = board.can_place("ACTOR", 3, 2, "across", require_intersection=False)
    assert not adj_ok

    # Conflicting intersection letter should be rejected.
    conflict_ok, _ = board.can_place("MERGER", 0, 2, "down", require_intersection=True)
    assert not conflict_ok

    # Valid perpendicular crossing on 'A' at (2, 2) should succeed.
    cross_ok, inter = board.can_place("ACTOR", 2, 2, "down", require_intersection=True)
    assert cross_ok and inter == 1


def test_validator_rejects_disconnected_graph() -> None:
    grid = [
        "CAT######",
        "#########",
        "DOG######",
        "#########",
        "#########",
        "#########",
        "#########",
        "#########",
        "#########",
    ]
    placed = [
        PlacedWord(id="1A", direction="across", row=1, col=1, answer="CAT"),
        PlacedWord(id="2A", direction="across", row=3, col=1, answer="DOG"),
    ]
    errs = validate_grid_and_words(grid, placed, expected_word_count=2)
    assert any("not all connected" in e for e in errs)


def test_pool_fallback_handles_difficult_word_set() -> None:
    hard_words = ["CRICKET", "PREMIERE", "SUMMIT", "MARKET", "QUANTUM", "DERBY", "OSCAR", "TARIFF"]
    backups = ["GOAL", "TOUR", "CHIP", "BOND", "SHOW", "RATE"]
    best, chosen = find_grid_with_pool_fallback(hard_words, backups, seed=42)
    assert len(chosen) == 8
    assert validate_grid_and_words(best.grid, best.placed_words) == []
    assert 0.0 <= best.quality_score <= 1.0


def test_clue_leakage_catches_punctuation_and_word_boundaries() -> None:
    assert clue_leaks_answer("Big merger announced today", "MERGER")
    assert clue_leaks_answer("A war-torn region", "WART")
    assert clue_leaks_answer("Saw a red flag", "WAR")
    assert not clue_leaks_answer("Annual spending plan raising funds", "BUDGET")


def test_score_grid_layout_prefers_compact_balanced_grids() -> None:
    data = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
    placed = [
        PlacedWord(id=w["id"], direction=w["direction"], row=w["row"], col=w["col"], answer=w["answer"])
        for w in data["words"]
    ]
    ev = score_grid_layout(data["grid"], placed)
    assert ev.intersection_count == 7
    assert ev.across_count == 3 and ev.down_count == 5
    assert 0.0 < ev.quality_score <= 1.0
