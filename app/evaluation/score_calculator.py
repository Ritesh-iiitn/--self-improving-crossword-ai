from __future__ import annotations

from collections import defaultdict

from app.schemas.player_schema import PersonaSimulationResult


def aggregate_topic_performance(
    persona_results: dict[str, PersonaSimulationResult],
) -> dict[str, dict[str, int]]:
    """Aggregate solved and missed counts per canonical topic across all personas."""
    summary: dict[str, dict[str, int]] = defaultdict(lambda: {"solved": 0, "missed": 0, "total": 0})
    for result in persona_results.values():
        for topic, counts in result.topic_performance.items():
            solved = counts.get("solved", 0)
            missed = counts.get("missed", 0)
            summary[topic]["solved"] += solved
            summary[topic]["missed"] += missed
            summary[topic]["total"] += solved + missed
    return {topic: dict(vals) for topic, vals in summary.items()}


def compute_persona_summary(result: PersonaSimulationResult) -> dict[str, float | int | bool]:
    return {
        "words_solved": result.words_solved,
        "incorrect_attempts": result.incorrect_attempts,
        "total_attempts": result.total_attempts,
        "max_consecutive_misses": result.max_consecutive_misses,
        "final_consecutive_misses": result.final_consecutive_misses,
        "gave_up": result.gave_up,
        "success_rate": result.success_rate,
        "difficulty_loss": result.difficulty_loss,
    }


def compute_mean_words_solved(persona_results: dict[str, PersonaSimulationResult]) -> float:
    if not persona_results:
        return 0.0
    return round(sum(r.words_solved for r in persona_results.values()) / len(persona_results), 4)
