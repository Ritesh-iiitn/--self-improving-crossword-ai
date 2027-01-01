from __future__ import annotations

from dataclasses import dataclass, field

from app.evaluation.difficulty_analyzer import TARGET_HIGH, TARGET_LOW
from app.schemas.player_schema import RoundEvaluationReport

PERSONA_TOPIC_MAP = {
    "sports_fan": "sports",
    "entertainment_fan": "entertainment",
    "current_affairs_fan": "current_affairs",
}


@dataclass
class FeedbackDiagnosis:
    problems: list[str] = field(default_factory=list)
    signed_target_error: float = 0.0  # Negative => too hard, Positive => too easy
    persona_errors: dict[str, float] = field(default_factory=dict)
    score_spread: int = 0
    any_gave_up: bool = False
    all_in_target_band: bool = False


class FeedbackAnalyzer:
    """Diagnoses persona-level difficulty shortfalls, excessive ease, and topic imbalance."""

    def diagnose(
        self,
        report: RoundEvaluationReport,
        target_low: int = TARGET_LOW,
        target_high: int = TARGET_HIGH,
    ) -> FeedbackDiagnosis:
        problems: list[str] = []
        persona_errors: dict[str, float] = {}
        scores: list[int] = []
        any_gave_up = False

        for persona, res in report.persona_results.items():
            scores.append(res.words_solved)
            if res.gave_up:
                any_gave_up = True

            if res.words_solved < target_low:
                err = float(res.words_solved - target_low)  # Negative => too hard
                persona_errors[persona] = err
                msg = (
                    f"{persona} solved {res.words_solved}/8 (below target {target_low}-{target_high})"
                    f"{' and gave up' if res.gave_up else ''}: insufficient accessibility"
                )
                problems.append(msg)
            elif res.words_solved > target_high:
                err = float(res.words_solved - target_high)  # Positive => too easy
                persona_errors[persona] = err
                problems.append(
                    f"{persona} solved {res.words_solved}/8 (above target {target_low}-{target_high}): "
                    "puzzle too easy for this persona"
                )
            else:
                persona_errors[persona] = 0.0

        spread = (max(scores) - min(scores)) if scores else 0
        if spread >= 3:
            problems.append(
                f"High inter-persona score spread ({spread} words): rebalance topic selection across personas"
            )

        # Signed aggregate error guides overall difficulty (emphasize struggling personas).
        if persona_errors:
            weighted_sum = 0.0
            for err in persona_errors.values():
                weighted_sum += err * 1.25 if err < 0 else err
            signed_error = weighted_sum / len(persona_errors)
        else:
            signed_error = 0.0

        if not problems:
            problems.append("All three personas landed inside the target 5-6 solved band; stabilize parameters.")

        return FeedbackDiagnosis(
            problems=problems,
            signed_target_error=round(signed_error, 4),
            persona_errors=persona_errors,
            score_spread=spread,
            any_gave_up=any_gave_up,
            all_in_target_band=report.all_in_target_band,
        )
