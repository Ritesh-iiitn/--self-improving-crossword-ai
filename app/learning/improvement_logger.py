from __future__ import annotations

import json
import logging
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.schemas.player_schema import OptimizationRecord, RoundEvaluationReport

logger = logging.getLogger("newscrossword.learning.improvement_logger")

DEFAULT_IMPROVEMENT_LOG_PATH = Path("logs/improvement_log.json")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _numeric_delta(before: Any, after: Any) -> float | int | dict[str, float] | None:
    if isinstance(before, bool) or isinstance(after, bool):
        return None
    if isinstance(before, int) and isinstance(after, int):
        return after - before
    if isinstance(before, (int, float)) and isinstance(after, (int, float)):
        return round(float(after) - float(before), 4)
    if isinstance(before, dict) and isinstance(after, dict):
        deltas: dict[str, float] = {}
        for k in after:
            if k in before and isinstance(before[k], (int, float)) and isinstance(after[k], (int, float)):
                deltas[k] = round(float(after[k]) - float(before[k]), 4)
        return deltas if deltas else None
    return None


def _build_change_reasons(
    record: OptimizationRecord,
    report: RoundEvaluationReport,
) -> dict[str, str]:
    """Generate transparent, data-grounded reasons for every changed optimizer parameter."""
    reasons: dict[str, str] = {}
    scores = {k: v.words_solved for k, v in report.persona_results.items()}
    mean_s = report.mean_words_solved
    spread = (max(scores.values()) - min(scores.values())) if scores else 0
    any_gave_up = any(v.gave_up for v in report.persona_results.values())
    direction = record.expected_objective_direction

    for param, diff in record.parameters_changed.items():
        old_val = diff.get("from")
        new_val = diff.get("to")
        if param == "overall_difficulty":
            reasons[param] = (
                f"Adjusted overall difficulty ({old_val} → {new_val}) because mean solved was "
                f"{mean_s:.2f}/8 (target 5–6, direction: {direction})."
            )
        elif param == "clue_complexity":
            reasons[param] = (
                f"Adjusted clue complexity ({old_val} → {new_val}) in alignment with overall difficulty "
                f"update (loss before update: {report.combined_loss:.4f})."
            )
        elif param == "clue_hint_directness":
            reasons[param] = (
                f"Adjusted clue hint directness ({old_val} → {new_val}) to bring persona scores "
                f"{scores} closer to the 5–6 target band."
            )
        elif param == "answer_familiarity":
            reasons[param] = (
                f"Adjusted answer familiarity ({old_val} → {new_val}) to tune word accessibility "
                f"from round {report.round_number} results ({scores})."
            )
        elif param == "news_relevance_threshold":
            reasons[param] = (
                f"Adjusted news relevance threshold ({old_val} → {new_val}) based on target error "
                f"direction ({direction})."
            )
        elif param == "topic_weights":
            parts = []
            if isinstance(old_val, dict) and isinstance(new_val, dict):
                for topic_key, updated_w in new_val.items():
                    prev_w = old_val.get(topic_key)
                    if isinstance(prev_w, (int, float)) and isinstance(updated_w, (int, float)):
                        verb = "boosted" if updated_w > prev_w else "lowered"
                        parts.append(f"{verb} '{topic_key}' ({prev_w} → {updated_w})")
            detail = "; ".join(parts) if parts else f"{old_val} → {new_val}"
            reasons[param] = f"Rebalanced topic weights per persona score deviation ({scores}): {detail}."
        elif param == "cross_persona_balance_weight":
            reasons[param] = (
                f"Increased cross-persona balance weight ({old_val} → {new_val}) because inter-persona "
                f"score spread reached {spread} words."
            )
        elif param == "max_words_per_topic":
            reasons[param] = (
                f"Lowered max words per topic ({old_val} → {new_val}) to prevent category skew "
                f"after observing score spread of {spread} words."
            )
        elif param == "preferred_word_length_min":
            reasons[param] = (
                f"Lowered minimum preferred word length ({old_val} → {new_val}) "
                f"{'after at least one persona gave up' if any_gave_up else 'to improve accessibility'}."
            )
        elif param == "preferred_word_length_max":
            verb = "Increased" if (isinstance(new_val, (int, float)) and isinstance(old_val, (int, float)) and new_val > old_val) else "Reduced"
            reasons[param] = (
                f"{verb} maximum preferred word length ({old_val} → {new_val}) based on mean solved "
                f"({mean_s:.2f}/8 vs target 5–6)."
            )
        elif param == "learning_rate":
            reasons[param] = (
                f"Decayed learning rate ({old_val} → {new_val}) to stabilize parameters after all "
                f"personas landed inside the 5–6 target band."
            )
        else:
            reasons[param] = f"Updated {param} ({old_val} → {new_val}) from round {report.round_number} feedback."

    return reasons


def build_improvement_entry(
    report: RoundEvaluationReport,
    record: OptimizationRecord,
) -> dict[str, Any]:
    """Build a single structured training improvement log entry from real round results."""
    words_solved = {k: v.words_solved for k, v in report.persona_results.items()}
    gave_up = {k: v.gave_up for k, v in report.persona_results.items()}
    avg_rate_pct = (
        round(
            (sum(v.success_rate for v in report.persona_results.values()) / len(report.persona_results)) * 100.0,
            2,
        )
        if report.persona_results
        else 0.0
    )

    exact_changes: dict[str, dict[str, Any]] = {}
    for param, diff in record.parameters_changed.items():
        old_val = diff.get("from")
        new_val = diff.get("to")
        change_obj: dict[str, Any] = {"from": old_val, "to": new_val}
        delta = _numeric_delta(old_val, new_val)
        if delta is not None:
            change_obj["delta"] = delta
        exact_changes[param] = change_obj

    return {
        "round_number": report.round_number,
        "news_date": report.news_date,
        "puzzle_id": report.puzzle_id,
        "timestamp": _utc_now(),
        "words_solved_by_persona": words_solved,
        "gave_up_by_persona": gave_up,
        "average_player_performance": {
            "avg_words_solved": report.mean_words_solved,
            "avg_success_rate_pct": avg_rate_pct,
            "combined_loss": report.combined_loss,
            "all_in_target_band": report.all_in_target_band,
        },
        "performance_observations": list(record.identified_problems),
        "expected_objective_direction": record.expected_objective_direction,
        "parameters_before": record.previous_config.model_dump(mode="json"),
        "parameters_after": record.new_config.model_dump(mode="json"),
        "exact_changes": exact_changes,
        "change_reasons": _build_change_reasons(record, report),
    }


def append_improvement_log_entry(
    report: RoundEvaluationReport,
    record: OptimizationRecord,
    log_path: Path | None = None,
) -> Path:
    """Atomically append (or update by round_number) a training entry in `logs/improvement_log.json`.

    Never call this helper during final evaluation (`mode == 'evaluate'`).
    """
    target = Path(log_path) if log_path is not None else DEFAULT_IMPROVEMENT_LOG_PATH
    target.parent.mkdir(parents=True, exist_ok=True)

    existing_entries: list[dict[str, Any]] = []
    if target.exists():
        try:
            loaded = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                existing_entries = [e for e in loaded if isinstance(e, dict)]
        except (OSError, ValueError) as exc:
            logger.warning("Could not parse existing %s (%s); starting fresh list.", target, exc)

    entry = build_improvement_entry(report, record)
    # Upsert by round_number so restarting a training run never leaves duplicate rounds.
    kept = [e for e in existing_entries if e.get("round_number") != entry["round_number"]]
    kept.append(entry)
    kept.sort(key=lambda e: int(e.get("round_number", 0)))

    # Atomic write via temp file in same directory + os.replace so crashes cannot corrupt JSON.
    fd, tmp_name = tempfile.mkstemp(prefix=".improvement_log_", suffix=".tmp", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(kept, handle, indent=2, ensure_ascii=False)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, target)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise

    logger.info(
        "Persisted improvement log entry for round %d (%s) to %s (total entries=%d)",
        report.round_number,
        report.puzzle_id,
        target,
        len(kept),
    )
    return target
