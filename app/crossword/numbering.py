from __future__ import annotations

from app.crossword.word_placer import GRID_SIZE, Placement
from app.schemas.puzzle_schema import PlacedWord


def extract_canonical_runs(grid: list[str]) -> dict[str, tuple[str, int, int, str]]:
    """Extract canonical crossword runs matching check_puzzle.py numbering identically."""
    size = len(grid)

    def at(r: int, c: int) -> str:
        return grid[r][c] if 0 <= r < size and 0 <= c < size else "#"

    runs: dict[str, tuple[str, int, int, str]] = {}
    number = 0
    for r in range(size):
        for c in range(size):
            if at(r, c) == "#":
                continue
            starts: list[tuple[str, str]] = []
            for direction, dr, dc in (("across", 0, 1), ("down", 1, 0)):
                if at(r - dr, c - dc) == "#" and at(r + dr, c + dc) != "#":
                    word = ""
                    y, x = r, c
                    while at(y, x) != "#":
                        word += at(y, x)
                        y += dr
                        x += dc
                    starts.append((direction, word))
            if starts:
                number += 1
                for direction, word in starts:
                    word_id = f"{number}{direction[0].upper()}"
                    runs[word_id] = (direction, r + 1, c + 1, word)
    return runs


def assign_word_numbers(grid: list[str], placements: list[Placement] | tuple[Placement, ...] | None = None) -> list[PlacedWord]:
    """Return canonically numbered 1-indexed PlacedWord entries sorted by clue number then direction."""
    runs = extract_canonical_runs(grid)
    if placements is not None:
        expected = {(p.direction, p.row + 1, p.col + 1, p.answer) for p in placements}
        actual = set(runs.values())
        if expected != actual:
            raise ValueError(
                f"Grid runs do not match placed words. Missing: {expected - actual}; Extra: {actual - expected}"
            )

    def sort_key(item: tuple[str, tuple[str, int, int, str]]) -> tuple[int, int]:
        word_id = item[0]
        num = int(word_id[:-1])
        dir_order = 0 if word_id.endswith("A") else 1
        return (num, dir_order)

    result: list[PlacedWord] = []
    for word_id, (direction, row, col, answer) in sorted(runs.items(), key=sort_key):
        if direction not in ("across", "down"):
            raise ValueError(f"Invalid direction: {direction}")
        result.append(
            PlacedWord(
                id=word_id,
                direction=direction,  # type: ignore[arg-type]
                row=row,
                col=col,
                answer=answer,
            )
        )
    return result


def verify_grid_dimensions(grid: list[str], size: int = GRID_SIZE) -> bool:
    return len(grid) == size and all(len(row) == size for row in grid)
