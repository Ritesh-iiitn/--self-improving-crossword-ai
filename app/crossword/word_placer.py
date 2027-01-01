from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

GRID_SIZE = 9
Direction = Literal["across", "down"]
DIR_DELTAS: dict[Direction, tuple[int, int]] = {
    "across": (0, 1),
    "down": (1, 0),
}


@dataclass(frozen=True)
class Placement:
    """Internal 0-indexed word placement on the 9x9 grid."""

    answer: str
    direction: Direction
    row: int  # 0-indexed
    col: int  # 0-indexed

    @property
    def cells(self) -> list[tuple[int, int, str]]:
        dr, dc = DIR_DELTAS[self.direction]
        return [(self.row + i * dr, self.col + i * dc, ch) for i, ch in enumerate(self.answer)]


class CrosswordBoard:
    """Mutable 9x9 crossword grid enforcing strict placement and adjacency invariants."""

    def __init__(self, size: int = GRID_SIZE) -> None:
        self.size = size
        self.grid: list[list[str]] = [["#" for _ in range(size)] for _ in range(size)]
        self.cell_dirs: list[list[set[Direction]]] = [[set() for _ in range(size)] for _ in range(size)]
        self.cell_refs: list[list[int]] = [[0 for _ in range(size)] for _ in range(size)]
        self.placements: list[Placement] = []

    def in_bounds(self, r: int, c: int) -> bool:
        return 0 <= r < self.size and 0 <= c < self.size

    def char_at(self, r: int, c: int) -> str:
        return self.grid[r][c] if self.in_bounds(r, c) else "#"

    def can_place(self, word: str, row: int, col: int, direction: Direction, require_intersection: bool) -> tuple[bool, int]:
        """Return (is_valid, intersection_count) for placing `word` at 0-indexed `(row, col)`."""
        word = word.upper()
        length = len(word)
        if length < 3 or length > self.size:
            return False, 0

        dr, dc = DIR_DELTAS[direction]
        end_r = row + (length - 1) * dr
        end_c = col + (length - 1) * dc
        if not (self.in_bounds(row, col) and self.in_bounds(end_r, end_c)):
            return False, 0

        # Ensure word does not butt end-to-end against another letter (which would merge runs).
        if self.char_at(row - dr, col - dc) != "#":
            return False, 0
        if self.char_at(end_r + dr, end_c + dc) != "#":
            return False, 0

        intersections = 0
        for i, ch in enumerate(word):
            r = row + i * dr
            c = col + i * dc
            existing = self.grid[r][c]

            if existing != "#":
                # Letter must match and cannot overlap a word in the same direction.
                if existing != ch:
                    return False, 0
                if direction in self.cell_dirs[r][c]:
                    return False, 0
                intersections += 1
            else:
                # Perpendicular neighbors of a newly filled cell must be empty
                # to prevent accidental 2+ letter side-by-side runs.
                if self.char_at(r - dc, c - dr) != "#":
                    return False, 0
                if self.char_at(r + dc, c + dr) != "#":
                    return False, 0

        if require_intersection and intersections == 0:
            return False, 0

        return True, intersections

    def place(self, placement: Placement) -> list[tuple[int, int]]:
        """Apply a validated placement and return the list of cells modified (for undo)."""
        dr, dc = DIR_DELTAS[placement.direction]
        placed_cells: list[tuple[int, int]] = []
        for i, ch in enumerate(placement.answer):
            r = placement.row + i * dr
            c = placement.col + i * dc
            self.grid[r][c] = ch
            self.cell_dirs[r][c].add(placement.direction)
            self.cell_refs[r][c] += 1
            placed_cells.append((r, c))
        self.placements.append(placement)
        return placed_cells

    def undo(self, placement: Placement) -> None:
        """Undo the most recent placement exactly."""
        if not self.placements or self.placements[-1] != placement:
            raise ValueError("Undo placement must match the last placed word")
        self.placements.pop()
        dr, dc = DIR_DELTAS[placement.direction]
        for i in range(len(placement.answer)):
            r = placement.row + i * dr
            c = placement.col + i * dc
            self.cell_dirs[r][c].discard(placement.direction)
            self.cell_refs[r][c] -= 1
            if self.cell_refs[r][c] == 0:
                self.grid[r][c] = "#"

    def candidate_placements_for(self, word: str) -> list[tuple[Placement, int]]:
        """Enumerate valid placements intersecting existing letters (or anchor cells if empty)."""
        word = word.upper()
        candidates: list[tuple[Placement, int]] = []

        if not self.placements:
            # First word: consider all rows/cols ordered center-out (edges included for tight 9x9 packing).
            mid = self.size // 2
            offsets = sorted(range(self.size), key=lambda x: abs(x - mid))
            for direction in ("across", "down"):
                max_start = self.size - len(word)
                starts = sorted(range(max_start + 1), key=lambda s: abs((s + len(word) / 2.0) - (self.size / 2.0)))
                for orth in offsets:
                    for start in starts:
                        r, c = (orth, start) if direction == "across" else (start, orth)
                        ok, inter = self.can_place(word, r, c, direction, require_intersection=False)
                        if ok:
                            candidates.append((Placement(word, direction, r, c), inter))
            return candidates

        # Index occupied cells by letter for fast intersection lookup.
        letter_positions: dict[str, list[tuple[int, int]]] = {}
        for r in range(self.size):
            for c in range(self.size):
                ch = self.grid[r][c]
                if ch != "#":
                    letter_positions.setdefault(ch, []).append((r, c))

        seen: set[tuple[Direction, int, int]] = set()
        for idx, ch in enumerate(word):
            for r, c in letter_positions.get(ch, ()):
                occupied_dirs = self.cell_dirs[r][c]
                for direction in ("across", "down"):
                    if direction in occupied_dirs:
                        continue
                    dr, dc = DIR_DELTAS[direction]
                    sr = r - idx * dr
                    sc = c - idx * dc
                    key = (direction, sr, sc)
                    if key in seen:
                        continue
                    seen.add(key)
                    ok, inter = self.can_place(word, sr, sc, direction, require_intersection=True)
                    if ok:
                        candidates.append((Placement(word, direction, sr, sc), inter))

        return candidates

    def serialize(self) -> list[str]:
        return ["".join(row) for row in self.grid]

    def snapshot(self) -> tuple[list[str], tuple[Placement, ...]]:
        return (self.serialize(), tuple(self.placements))
