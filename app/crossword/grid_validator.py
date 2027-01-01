from __future__ import annotations

import re
from datetime import date

import networkx as nx

from app.crossword.numbering import extract_canonical_runs
from app.schemas.puzzle_schema import GRID_SIZE, MIN_ANSWER_LEN, WORD_COUNT, PlacedWord, PuzzleExport

ALLOWED_CANONICAL_TOPICS = {"sports", "entertainment", "current_affairs", "other"}


def build_intersection_graph(placed_words: list[PlacedWord]) -> nx.Graph:
    """Build a NetworkX graph where words are nodes and shared cells are edges."""
    graph = nx.Graph()
    cell_owner: dict[tuple[int, int], list[tuple[str, str]]] = {}

    for word in placed_words:
        graph.add_node(
            word.id,
            direction=word.direction,
            answer=word.answer,
            row=word.row,
            col=word.col,
            length=len(word.answer),
        )
        dr, dc = (0, 1) if word.direction == "across" else (1, 0)
        for i, ch in enumerate(word.answer):
            coord = (word.row - 1 + i * dr, word.col - 1 + i * dc)
            cell_owner.setdefault(coord, []).append((word.id, ch))

    for (r, c), owners in cell_owner.items():
        if len(owners) >= 2:
            for i in range(len(owners)):
                for j in range(i + 1, len(owners)):
                    id_a, ch_a = owners[i]
                    id_b, ch_b = owners[j]
                    graph.add_edge(
                        id_a,
                        id_b,
                        row=r + 1,
                        col=c + 1,
                        letter=ch_a,
                        conflict=(ch_a != ch_b),
                    )
    return graph


def clue_leaks_answer(clue: str, answer: str) -> bool:
    """Match check_puzzle.py's strict substring check after stripping non-letters."""
    normalized_clue = re.sub(r"[^a-z]", "", clue.lower())
    return answer.strip().lower() in normalized_clue


def validate_grid_and_words(grid: list[str], placed_words: list[PlacedWord], expected_word_count: int = WORD_COUNT) -> list[str]:
    """Validate all structural crossword constraints including NetworkX connectivity."""
    errors: list[str] = []
    if len(grid) != GRID_SIZE or any(len(row) != GRID_SIZE or not re.fullmatch(r"[A-Z#]+", row) for row in grid):
        return [f"grid must be {GRID_SIZE} strings of {GRID_SIZE} characters, A-Z or #"]

    if len(placed_words) != expected_word_count:
        errors.append(f"need exactly {expected_word_count} words, got {len(placed_words)}")

    ids = [w.id for w in placed_words]
    answers = [w.answer for w in placed_words]
    if len(set(ids)) != len(ids):
        errors.append("duplicate word ids")
    if len(set(answers)) != len(answers):
        errors.append("duplicate answers")

    for w in placed_words:
        if len(w.answer) < MIN_ANSWER_LEN:
            errors.append(f"{w.id}: answer shorter than {MIN_ANSWER_LEN} letters")

    # Verify grid cells match every placed word with no conflicting letters.
    expected_cells: dict[tuple[int, int], str] = {}
    for w in placed_words:
        dr, dc = (0, 1) if w.direction == "across" else (1, 0)
        for i, ch in enumerate(w.answer):
            r = w.row - 1 + i * dr
            c = w.col - 1 + i * dc
            if not (0 <= r < GRID_SIZE and 0 <= c < GRID_SIZE):
                errors.append(f"{w.id}: out of bounds at ({r + 1}, {c + 1})")
                continue
            if grid[r][c] != ch:
                errors.append(f"{w.id}: grid mismatch at ({r + 1}, {c + 1}): expected {ch}, got {grid[r][c]}")
            if (r, c) in expected_cells and expected_cells[(r, c)] != ch:
                errors.append(f"{w.id}: letter conflict at ({r + 1}, {c + 1})")
            expected_cells[(r, c)] = ch

    # Verify exact canonical numbering and no accidental adjacent runs.
    runs = extract_canonical_runs(grid)
    listed = {w.id: (w.direction, w.row, w.col, w.answer) for w in placed_words}
    for k in runs.keys() | listed.keys():
        if runs.get(k) != listed.get(k):
            errors.append(f"{k}: grid has {runs.get(k)}, words has {listed.get(k)}")

    # Verify NetworkX intersection graph connectivity.
    if placed_words:
        graph = build_intersection_graph(placed_words)
        if any(data.get("conflict") for _, _, data in graph.edges(data=True)):
            errors.append("conflicting letter intersection detected in word graph")
        if not nx.is_connected(graph):
            components = list(nx.connected_components(graph))
            errors.append(f"words are not all connected ({len(components)} components)")

    return errors


def validate_puzzle_export(puzzle: PuzzleExport) -> list[str]:
    """Full internal validation: structure + connectivity + clue leakage + provenance + plays."""
    placed = [
        PlacedWord(id=w.id, direction=w.direction, row=w.row, col=w.col, answer=w.answer)
        for w in puzzle.words
    ]
    errors = validate_grid_and_words(puzzle.grid, placed, expected_word_count=WORD_COUNT)

    try:
        date.fromisoformat(puzzle.news_date)
    except ValueError:
        errors.append("invalid news_date ISO format")

    if not puzzle.puzzle_id.strip():
        errors.append("puzzle_id is empty")

    for w in puzzle.words:
        if w.topic.value not in ALLOWED_CANONICAL_TOPICS:
            errors.append(f"{w.id}: unknown topic {w.topic}")
        if clue_leaks_answer(w.clue, w.answer):
            errors.append(f"{w.id}: clue contains the answer '{w.answer}'")
        if not w.source.url.startswith(("http://", "https://")):
            errors.append(f"{w.id}: invalid source url")
        if w.source.published_date != puzzle.news_date:
            errors.append(f"{w.id}: source published_date {w.source.published_date} != {puzzle.news_date}")

    limits = {"sports_fan": 3, "entertainment_fan": 4, "current_affairs_fan": 6}
    word_map = {w.id: w.answer for w in puzzle.words}
    if sorted(p.persona for p in puzzle.plays) != sorted(limits):
        errors.append("need exactly one play per persona")

    for play in puzzle.plays:
        limit = limits[play.persona]
        streak = 0
        solved: set[str] = set()
        for attempt in play.attempts:
            if attempt.word not in word_map:
                errors.append(f"{play.persona}: unknown word {attempt.word}")
                continue
            if streak >= limit:
                errors.append(f"{play.persona}: kept playing after giving up")
                break
            if attempt.guess == word_map[attempt.word]:
                solved.add(attempt.word)
                streak = 0
            else:
                streak += 1
        if play.gave_up != (streak >= limit):
            errors.append(f"{play.persona}: gave_up does not match attempt streak")
        if play.words_solved != len(solved):
            errors.append(f"{play.persona}: words_solved should be {len(solved)}, got {play.words_solved}")

    return errors
