from __future__ import annotations

from app.schemas.player_schema import CreatorConfig
from app.storage.repository import ExperimentRepository


def clamp(value: float, low: float, high: float) -> float:
    return round(max(low, min(high, value)), 4)


def compute_config_diff(
    previous: CreatorConfig,
    updated: CreatorConfig,
) -> dict[str, dict[str, float | int | dict[str, float]]]:
    """Return a clean structured diff of only the parameters that actually changed."""
    diff: dict[str, dict[str, float | int | dict[str, float]]] = {}
    scalar_fields = [
        "overall_difficulty",
        "clue_complexity",
        "answer_familiarity",
        "news_relevance_threshold",
        "preferred_word_length_min",
        "preferred_word_length_max",
        "clue_hint_directness",
        "cross_persona_balance_weight",
        "max_words_per_topic",
        "learning_rate",
    ]
    for field in scalar_fields:
        old_val = getattr(previous, field)
        new_val = getattr(updated, field)
        if old_val != new_val:
            diff[field] = {"from": old_val, "to": new_val}

    topic_changes = {
        k: round(updated.topic_weights[k], 4)
        for k in updated.topic_weights
        if round(previous.topic_weights.get(k, 0.0), 4) != round(updated.topic_weights[k], 4)
    }
    if topic_changes:
        diff["topic_weights"] = {
            "from": {k: round(previous.topic_weights.get(k, 0.0), 4) for k in topic_changes},
            "to": topic_changes,
        }
    return diff


class ConfigManager:
    """Loads, validates, clamps, and persists CreatorConfig versions in SQLite."""

    def __init__(self, repository: ExperimentRepository) -> None:
        self.repository = repository

    def load_current(self) -> CreatorConfig:
        return self.repository.get_or_create_initial_config()

    def persist_updated(self, config: CreatorConfig, source_round: int, notes: str = "") -> CreatorConfig:
        return self.repository.save_creator_config(config, source_round=source_round, notes=notes)
