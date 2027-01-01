from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from typing import Any

from app.schemas.puzzle_schema import PuzzleExport


def run_authoritative_check(puzzle_dict: dict[str, Any], checker_path: Path | None = None) -> list[str]:
    """Validate a puzzle dict using the unmodified assignment-provided check_puzzle.py."""
    path = checker_path or (Path(__file__).resolve().parents[2] / "check_puzzle.py")
    spec = importlib.util.spec_from_file_location("check_puzzle_authoritative", str(path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load authoritative validator from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return list(module.check(puzzle_dict))


def export_puzzle_json(
    puzzle: PuzzleExport,
    output_path: Path,
    validate: bool = True,
) -> Path:
    """Serialize a PuzzleExport matching sample_puzzle.json and optionally verify via check_puzzle.py."""
    payload = puzzle.model_dump(mode="json")
    if validate:
        errors = run_authoritative_check(payload)
        if errors:
            raise ValueError(f"Puzzle failed authoritative check_puzzle.py validation: {errors}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False)
        handle.write("\n")
    return output_path


def export_json_artifact(data: Any, output_path: Path) -> Path:
    """Write a report or optimization log JSON artifact."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if hasattr(data, "model_dump"):
        payload = data.model_dump(mode="json")
    else:
        payload = data
    with output_path.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, ensure_ascii=False, default=str)
        handle.write("\n")
    return output_path
