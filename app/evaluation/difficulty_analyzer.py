from __future__ import annotations

from app.schemas.player_schema import PersonaSimulationResult

TARGET_LOW = 5
TARGET_HIGH = 6


def compute_persona_difficulty_loss(
    words_solved: int,
    gave_up: bool = False,
    target_low: int = TARGET_LOW,
    target_high: int = TARGET_HIGH,
) -> float:
    """Asymmetric target-band loss for a single persona.

    - Below 5: penalize insufficient accessibility (slightly stronger weight to discourage frustration).
    - Between 5 and 6 inclusive: ZERO difficulty penalty.
    - Above 6: penalize excessive ease.
    """
    if words_solved < target_low:
        shortfall = target_low - words_solved
        loss = 1.25 * (shortfall ** 2)
        if gave_up:
            loss += 0.35
        return round(loss, 4)
    if words_solved > target_high:
        excess = words_solved - target_high
        return round(1.0 * (excess ** 2), 4)
    return 0.0


def compute_combined_objective(
    persona_results: dict[str, PersonaSimulationResult],
    target_low: int = TARGET_LOW,
    target_high: int = TARGET_HIGH,
    imbalance_weight: float = 0.25,
) -> tuple[float, dict[str, PersonaSimulationResult]]:
    """Minimize combined band loss + inter-persona imbalance so all 3 personas are balanced."""
    updated: dict[str, PersonaSimulationResult] = {}
    band_losses: list[float] = []
    scores: list[int] = []

    for name, res in persona_results.items():
        p_loss = compute_persona_difficulty_loss(
            words_solved=res.words_solved,
            gave_up=res.gave_up,
            target_low=target_low,
            target_high=target_high,
        )
        updated[name] = res.model_copy(update={"difficulty_loss": p_loss})
        band_losses.append(p_loss)
        scores.append(res.words_solved)

    if scores:
        mean_score = sum(scores) / len(scores)
        variance = sum((s - mean_score) ** 2 for s in scores) / len(scores)
    else:
        variance = 0.0

    combined = sum(band_losses) + imbalance_weight * variance
    return round(combined, 4), updated
