from __future__ import annotations

import logging

from app.learning.config_manager import clamp, compute_config_diff
from app.learning.feedback_analyzer import PERSONA_TOPIC_MAP, FeedbackAnalyzer
from app.schemas.player_schema import (
    CreatorConfig,
    OptimizationRecord,
    RoundEvaluationReport,
)

logger = logging.getLogger("newscrossword.learning.optimizer")


class StrategyOptimizer:
    """Multi-objective bounded adaptive optimizer targeting 5-6 solved words per persona."""

    def __init__(self, feedback_analyzer: FeedbackAnalyzer | None = None) -> None:
        self.feedback_analyzer = feedback_analyzer or FeedbackAnalyzer()

    def optimize(
        self,
        current_config: CreatorConfig,
        report: RoundEvaluationReport,
    ) -> tuple[CreatorConfig, OptimizationRecord]:
        diagnosis = self.feedback_analyzer.diagnose(report)
        lr = current_config.learning_rate

        # Compute bounded normalized signal in [-1, 1]:
        # positive signed_target_error => too easy => increase difficulty.
        # negative signed_target_error => too hard => reduce difficulty / improve accessibility.
        signal = max(-1.0, min(1.0, diagnosis.signed_target_error / 2.5))

        new_diff = current_config.overall_difficulty
        new_complexity = current_config.clue_complexity
        new_familiarity = current_config.answer_familiarity
        new_rel_thresh = current_config.news_relevance_threshold
        new_directness = current_config.clue_hint_directness
        new_balance = current_config.cross_persona_balance_weight
        new_len_min = current_config.preferred_word_length_min
        new_len_max = current_config.preferred_word_length_max
        new_max_per_topic = current_config.max_words_per_topic
        new_lr = current_config.learning_rate
        new_topic_weights = dict(current_config.topic_weights)

        # Max single-round parameter step keeps optimization smooth & stable.
        step = lr * signal
        if abs(signal) > 0.01:
            new_diff = clamp(current_config.overall_difficulty + 0.55 * step, 0.12, 0.92)
            new_complexity = clamp(current_config.clue_complexity + 0.45 * step, 0.12, 0.92)
            new_directness = clamp(current_config.clue_hint_directness - 0.50 * step, 0.15, 0.95)
            new_familiarity = clamp(current_config.answer_familiarity - 0.40 * step, 0.20, 0.95)
            # When too hard, require stronger headline/news relevance; when too easy, allow subtler news links.
            new_rel_thresh = clamp(current_config.news_relevance_threshold - 0.25 * step, 0.15, 0.78)

        # Adjust topic selection weights per persona error (balances all three independently!).
        for persona_name, p_err in diagnosis.persona_errors.items():
            topic_key = PERSONA_TOPIC_MAP.get(persona_name)
            if not topic_key or topic_key not in new_topic_weights:
                continue
            if p_err < 0:
                # Persona struggled: boost its domain weight slightly (bounded).
                delta = min(0.18, 0.08 * abs(p_err))
                new_topic_weights[topic_key] = clamp(new_topic_weights[topic_key] + delta, 0.4, 1.8)
            elif p_err > 0:
                # Persona solved too easily: nudge its dominant weight gently down.
                delta = min(0.15, 0.07 * p_err)
                new_topic_weights[topic_key] = clamp(new_topic_weights[topic_key] - delta, 0.4, 1.8)

        # Inter-persona fairness balancing.
        if diagnosis.score_spread >= 2:
            new_balance = clamp(current_config.cross_persona_balance_weight + 0.08, 0.25, 0.95)
            new_max_per_topic = max(2, current_config.max_words_per_topic - 1) if diagnosis.score_spread >= 4 else current_config.max_words_per_topic
        elif diagnosis.all_in_target_band:
            # Decay learning rate once all personas hit the target band so config stabilizes.
            new_lr = clamp(current_config.learning_rate * 0.85, 0.06, 0.40)

        # Word length preference adaptation based on signed difficulty error.
        if diagnosis.signed_target_error <= -1.0 and current_config.preferred_word_length_max > 6:
            new_len_max = current_config.preferred_word_length_max - 1
        elif diagnosis.signed_target_error >= 1.0 and current_config.preferred_word_length_max < 8:
            new_len_max = current_config.preferred_word_length_max + 1

        if diagnosis.any_gave_up and new_len_min > 3:
            new_len_min = max(3, current_config.preferred_word_length_min - 1)

        proposed = CreatorConfig(
            version=current_config.version,
            overall_difficulty=new_diff,
            clue_complexity=new_complexity,
            answer_familiarity=new_familiarity,
            news_relevance_threshold=new_rel_thresh,
            topic_weights=new_topic_weights,
            preferred_word_length_min=new_len_min,
            preferred_word_length_max=new_len_max,
            clue_hint_directness=new_directness,
            cross_persona_balance_weight=new_balance,
            max_words_per_topic=new_max_per_topic,
            learning_rate=new_lr,
        )

        diff = compute_config_diff(current_config, proposed)
        if diagnosis.all_in_target_band:
            direction = "hold_target_band (loss=0 or minimal imbalance)"
        elif diagnosis.signed_target_error < 0:
            direction = "reduce_difficulty_and_boost_accessibility"
        else:
            direction = "increase_difficulty_and_reduce_excessive_ease"

        record = OptimizationRecord(
            round_number=report.round_number,
            puzzle_id=report.puzzle_id,
            news_date=report.news_date,
            previous_config=current_config,
            new_config=proposed,
            persona_scores={k: v.words_solved for k, v in report.persona_results.items()},
            identified_problems=diagnosis.problems,
            parameters_changed=diff,
            objective_before=report.combined_loss,
            expected_objective_direction=direction,
            notes=(
                f"Adjusted {len(diff)} parameter(s) from round {report.round_number} feedback "
                f"(loss_before={report.combined_loss:.4f}, signal={signal:.3f})."
            ),
        )

        logger.info(
            "Optimizer round %d: loss_before=%.4f, signal=%.3f, changed=%s",
            report.round_number,
            report.combined_loss,
            signal,
            list(diff.keys()),
        )
        return proposed, record
