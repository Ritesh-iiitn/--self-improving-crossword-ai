from __future__ import annotations

from pathlib import Path

from app.agents.creator_agent import CrosswordCreatorAgent, score_clue_candidate
from app.agents.llm_provider import HeuristicLLMProvider
from app.news.answer_extractor import CandidateAnswerExtractor
from app.news.news_classifier import NewsClassifier
from app.news.news_fetcher import load_fixture_articles
from app.schemas.news_schema import CanonicalTopic, DetailedTopic, NewsArticle, to_canonical_topic
from app.schemas.player_schema import CreatorConfig
from app.schemas.puzzle_schema import CandidateClue

FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "sample_news_8days.json"


def test_news_classifier_maps_six_categories_to_canonical_topics() -> None:
    classifier = NewsClassifier()
    cases = [
        ("Cricket captain takes last wicket in stadium match", DetailedTopic.SPORTS, CanonicalTopic.SPORTS),
        ("Lead actor premieres new movie album at festival", DetailedTopic.ENTERTAINMENT, CanonicalTopic.ENTERTAINMENT),
        ("Senate passes election law in parliament summit", DetailedTopic.POLITICS, CanonicalTopic.CURRENT_AFFAIRS),
        ("Bank merger lifts quarterly profit and revenue", DetailedTopic.BUSINESS, CanonicalTopic.CURRENT_AFFAIRS),
        ("Silicon chip startup builds quantum cloud server", DetailedTopic.TECHNOLOGY, CanonicalTopic.CURRENT_AFFAIRS),
    ]
    for title, expected_detail, expected_canon in cases:
        art = NewsArticle(
            article_id="id1",
            title=title,
            url="https://example.org/news/item",
            published_date="2026-12-20",
        )
        classified = classifier.classify(art)
        assert classified.detailed_topic == expected_detail
        assert classified.canonical_topic == expected_canon
        assert to_canonical_topic(classified.detailed_topic) == expected_canon


def test_answer_extractor_dedups_and_preserves_provenance() -> None:
    articles = load_fixture_articles(FIXTURE_PATH, target_date="2026-12-20")
    extractor = CandidateAnswerExtractor()
    config = CreatorConfig()
    candidates = extractor.extract_candidates(articles, config)
    answers = [c.answer for c in candidates]
    assert len(answers) == len(set(answers))
    assert all(3 <= len(a) <= 9 for a in answers)
    assert all(c.source.published_date == "2026-12-20" for c in candidates)
    assert all(c.source.url.startswith("http") for c in candidates)
    # Check stopwords excluded.
    assert "THE" not in answers and "SAID" not in answers


def test_clue_scorer_rejects_leaking_clue() -> None:
    articles = load_fixture_articles(FIXTURE_PATH, target_date="2026-12-20")
    candidates = CandidateAnswerExtractor().extract_candidates(articles, CreatorConfig())
    cand = candidates[0]
    leaking = CandidateClue(text=f"Clue directly naming {cand.answer.lower()} here", difficulty=0.5)
    scored = score_clue_candidate(leaking, cand, CreatorConfig())
    assert not scored.leakage_free
    assert scored.total_score == 0.0


def test_creator_agent_builds_balanced_valid_puzzle() -> None:
    articles = load_fixture_articles(FIXTURE_PATH, target_date="2026-12-20")
    creator = CrosswordCreatorAgent(llm_provider=HeuristicLLMProvider())
    draft = creator.create_puzzle("train-test", "2026-12-20", articles, CreatorConfig(), seed=42)
    assert len(draft.words) == 8
    assert len({w.answer for w in draft.words}) == 8
    assert draft.evaluated_grid.intersection_count >= 7
    topics = {w.topic for w in draft.words}
    assert len(topics) >= 2  # Multi-topic balance
