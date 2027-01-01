from __future__ import annotations

from app.schemas.news_schema import CandidateAnswer
from app.schemas.player_schema import CreatorConfig, PersonaNewsItem, PlayerClueView


def build_clue_generation_prompt(candidate: CandidateAnswer, config: CreatorConfig) -> str:
    difficulty_label = (
        "approachable and fairly direct"
        if config.overall_difficulty < 0.40
        else ("moderately challenging and witty" if config.overall_difficulty < 0.68 else "subtle, indirect, and challenging")
    )
    return (
        "You are an expert crossword clue editor writing factually grounded news crossword clues.\n"
        f"Target word: {candidate.answer} (length {len(candidate.answer)})\n"
        f"Topic: {candidate.detailed_topic.value}\n"
        f"Source headline ({candidate.source.published_date}): {candidate.source.title}\n"
        f"Supporting news context: {candidate.context_sentence}\n\n"
        f"Target difficulty: {config.overall_difficulty:.2f}/1.00 ({difficulty_label})\n"
        f"Clue complexity target: {config.clue_complexity:.2f}/1.00\n"
        f"Hint directness target: {config.clue_hint_directness:.2f}/1.00\n\n"
        "Strict rules:\n"
        "1. Generate exactly 3 distinct candidate clues in JSON matching the schema.\n"
        "2. Do NOT include the answer word (even as a substring across adjacent letters without spaces!) in any clue.\n"
        "3. Every clue must be strictly grounded in the provided headline/context. Do not invent facts.\n"
        "4. Vary clue style across the 3 candidates: one 'direct', one 'balanced', one 'cryptic_light'.\n"
        "5. Keep each clue concise (5 to 14 words), accurate, and enjoyable.\n"
    )


def build_clue_evaluation_prompt(
    answer: str,
    headline: str,
    context: str,
    clues: list[str],
    target_difficulty: float,
) -> str:
    numbered = "\n".join(f"{i + 1}. {c}" for i, c in enumerate(clues))
    return (
        "You are evaluating crossword clue candidates for factual accuracy and quality.\n"
        f"Answer: {answer}\n"
        f"Source headline: {headline}\n"
        f"Source context: {context}\n"
        f"Target difficulty: {target_difficulty:.2f}\n\n"
        f"Candidate clues:\n{numbered}\n\n"
        "Score each clue from 0.0 to 1.0 on factual_score, ambiguity_score (higher = less ambiguous), "
        "readability_score, news_relevance_score, and estimated difficulty (0.0 easy to 1.0 hard)."
    )


def build_player_guess_prompt(
    persona_name: str,
    persona_description: str,
    clue: PlayerClueView,
    accessible_news: list[PersonaNewsItem],
    miss_streak: int,
    miss_limit: int,
) -> str:
    # Only pass sanitized permitted news items — never pass solution grid or answer.
    news_lines: list[str] = []
    for item in accessible_news[:18]:
        if item.access_level == "full" and item.body_excerpt:
            snippet = item.body_excerpt[:350].replace("\n", " ")
            news_lines.append(f"[{item.detailed_topic.value} - FULL] {item.title}: {snippet}")
        else:
            news_lines.append(f"[{item.detailed_topic.value} - HEADLINE] {item.title}")
    news_block = "\n".join(news_lines) if news_lines else "(No accessible news items)"

    return (
        f"You are playing a 9x9 news crossword as persona: {persona_name}.\n"
        f"Persona profile: {persona_description}\n"
        f"Consecutive misses so far: {miss_streak} of {miss_limit} (reaching {miss_limit} makes you give up).\n\n"
        "Clue to solve:\n"
        f"- ID: {clue.id} ({clue.direction.upper()})\n"
        f"- Length: {clue.length} letters\n"
        f"- Known letter pattern from solved crossings: {clue.known_pattern}\n"
        f"- Clue: {clue.clue}\n\n"
        f"Your ONLY accessible news knowledge for this date:\n{news_block}\n\n"
        "Return JSON with:\n"
        "- guess: uppercase A-Z string of EXACTLY the required length (or empty string if completely unsure).\n"
        "- confidence: float 0.0 to 1.0.\n"
        "- reasoning: one short sentence citing the clue and/or accessible news.\n"
        "Do NOT invent words of the wrong length."
    )


def build_topic_classification_prompt(title: str, summary: str) -> str:
    return (
        "Classify this news article into exactly ONE category from:\n"
        "Sports, Entertainment, Politics, Business, Technology, Other.\n\n"
        f"Headline: {title}\n"
        f"Summary: {summary}\n"
    )
