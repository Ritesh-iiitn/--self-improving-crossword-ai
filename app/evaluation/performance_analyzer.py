from __future__ import annotations

from app.evaluation.difficulty_analyzer import TARGET_HIGH, TARGET_LOW, compute_combined_objective
from app.evaluation.score_calculator import aggregate_topic_performance, compute_mean_words_solved
from app.schemas.player_schema import PersonaSimulationResult, RoundEvaluationReport


class PerformanceAnalyzer:
    """Produces a complete structured evaluation report for a training or evaluation round."""

    def analyze_round(
        self,
        round_number: int,
        puzzle_id: str,
        news_date: str,
        config_version: int,
        persona_results: dict[str, PersonaSimulationResult],
        grid_quality_score: float,
        intersection_count: int,
        avg_clue_quality: float,
        avg_clue_difficulty: float,
    ) -> RoundEvaluationReport:
        combined_loss, scored_results = compute_combined_objective(persona_results)
        mean_solved = compute_mean_words_solved(scored_results)
        topic_summary = aggregate_topic_performance(scored_results)
        all_in_band = bool(scored_results) and all(
            TARGET_LOW <= r.words_solved <= TARGET_HIGH for r in scored_results.values()
        )

        # Track solve accuracy by word length as a difficulty proxy.
        short_ok = short_tot = long_ok = long_tot = 0
        for res in scored_results.values():
            for att in res.attempts:
                if att.word_length <= 5:
                    short_tot += 1
                    short_ok += int(att.correct)
                else:
                    long_tot += 1
                    long_ok += int(att.correct)

        clue_diff_summary = {
            "avg_target_clue_difficulty": round(avg_clue_difficulty, 4),
            "short_word_accuracy": round(short_ok / short_tot, 4) if short_tot else 0.0,
            "long_word_accuracy": round(long_ok / long_tot, 4) if long_tot else 0.0,
        }

        return RoundEvaluationReport(
            round_number=round_number,
            puzzle_id=puzzle_id,
            news_date=news_date,
            config_version=config_version,
            persona_results=scored_results,
            combined_loss=combined_loss,
            mean_words_solved=mean_solved,
            target_band=(TARGET_LOW, TARGET_HIGH),
            all_in_target_band=all_in_band,
            topic_summary=topic_summary,
            clue_difficulty_summary=clue_diff_summary,
            grid_quality_score=round(grid_quality_score, 4),
            intersection_count=intersection_count,
            avg_clue_quality=round(avg_clue_quality, 4),
        )
