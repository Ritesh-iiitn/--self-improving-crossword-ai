from __future__ import annotations

from pathlib import Path

from app.agents.player_agent import PlayerAgent
from app.news.news_fetcher import load_fixture_articles
from app.players.knowledge_filter import build_player_puzzle_view, filter_news_for_persona
from app.players.persona import get_persona_spec
from app.players.play_manager import PlayManager
from app.schemas.news_schema import CanonicalTopic, DetailedTopic, NewsSourceMeta
from app.schemas.player_schema import GuessDecision, PersonaNewsItem, PlayerClueView
from app.schemas.puzzle_schema import WordEntry

FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "sample_news_8days.json"


class ScriptedPlayerAgent(PlayerAgent):
    """Test double that verifies no hidden answer leaks and emits scripted guesses."""

    def __init__(self, guesses: list[str]) -> None:
        self.guesses = list(guesses)
        self.calls: list[PlayerClueView] = []

    def guess_word(
        self,
        persona_name: str,
        persona_description: str,
        clue: PlayerClueView,
        accessible_news: list[PersonaNewsItem],
        miss_streak: int,
        miss_limit: int,
    ) -> GuessDecision:
        self.calls.append(clue)
        # Ensure zero answer leak fields exist on PlayerClueView.
        payload = clue.model_dump()
        assert "answer" not in payload
        assert "source" not in payload
        assert "url" not in payload
        guess = self.guesses.pop(0) if self.guesses else ""
        return GuessDecision(word_id=clue.id, guess=guess, confidence=0.5)


def _sample_words() -> list[WordEntry]:
    src = NewsSourceMeta(title="Headline", url="https://example.org/a", published_date="2026-12-20")
    specs = [
        ("1A", "across", 1, 1, "ALPHA", CanonicalTopic.SPORTS),
        ("2A", "across", 2, 1, "BRAVO", CanonicalTopic.SPORTS),
        ("3A", "across", 3, 1, "DELTA", CanonicalTopic.ENTERTAINMENT),
        ("4A", "across", 4, 1, "EAGLE", CanonicalTopic.ENTERTAINMENT),
        ("5A", "across", 5, 1, "FOCUS", CanonicalTopic.CURRENT_AFFAIRS),
        ("6A", "across", 6, 1, "GLOBE", CanonicalTopic.CURRENT_AFFAIRS),
        ("7A", "across", 7, 1, "HOTEL", CanonicalTopic.CURRENT_AFFAIRS),
        ("8A", "across", 8, 1, "INDEX", CanonicalTopic.CURRENT_AFFAIRS),
    ]
    return [
        WordEntry(id=wid, direction=d, row=r, col=c, answer=ans, clue=f"Clue for {wid}", topic=t, source=src)
        for wid, d, r, c, ans, t in specs
    ]


def test_knowledge_filter_enforces_strict_persona_access() -> None:
    articles = load_fixture_articles(FIXTURE_PATH, target_date="2026-12-20")

    sports_items = filter_news_for_persona(articles, get_persona_spec("sports_fan"))
    for item in sports_items:
        if item.detailed_topic == DetailedTopic.SPORTS:
            assert item.access_level == "full" and item.body_excerpt
        else:
            assert item.access_level == "headline_only" and item.body_excerpt is None

    ent_items = filter_news_for_persona(articles, get_persona_spec("entertainment_fan"))
    for item in ent_items:
        if item.detailed_topic == DetailedTopic.ENTERTAINMENT:
            assert item.access_level == "full" and item.body_excerpt
        else:
            assert item.access_level == "headline_only" and item.body_excerpt is None

    ca_items = filter_news_for_persona(articles, get_persona_spec("current_affairs_fan"))
    for item in ca_items:
        if item.detailed_topic in {DetailedTopic.POLITICS, DetailedTopic.BUSINESS, DetailedTopic.TECHNOLOGY}:
            assert item.access_level == "full" and item.body_excerpt
        else:
            assert item.access_level == "headline_only" and item.body_excerpt is None


def test_player_view_never_leaks_answers_or_solution_grid() -> None:
    articles = load_fixture_articles(FIXTURE_PATH, target_date="2026-12-20")
    words = _sample_words()
    news = filter_news_for_persona(articles, get_persona_spec("sports_fan"))
    view = build_player_puzzle_view("p1", "2026-12-20", words, news)
    serialized = view.model_dump_json()
    for w in words:
        assert w.answer not in serialized
        assert w.source.url not in serialized
    assert "grid" not in view.model_dump()


def test_miss_limit_stops_immediately_and_records_gave_up() -> None:
    words = _sample_words()
    # Sports fan limit = 3 -> 3 wrong guesses must stop immediately.
    agent = ScriptedPlayerAgent(["WRONG", "WRONG", "WRONG", "ALPHA", "BRAVO"])
    play, res = PlayManager(agent).simulate_persona(
        get_persona_spec("sports_fan"), "p1", "2026-12-20", words, []
    )
    assert len(play.attempts) == 3
    assert play.gave_up is True
    assert play.words_solved == 0
    assert res.max_consecutive_misses == 3


def test_correct_guess_resets_consecutive_miss_streak() -> None:
    words = _sample_words()
    # Order matches numeric clue IDs when no news is supplied: 1A=ALPHA, 2A=BRAVO, 3A=DELTA, ...
    # Miss 2 -> Solve 3A -> Miss 2 -> Solve 6A -> Miss 2 (never hits limit 3!).
    agent = ScriptedPlayerAgent(["", "WRONG", "DELTA", "WRONG", "", "GLOBE", "WRONG", ""])
    play, res = PlayManager(agent).simulate_persona(
        get_persona_spec("sports_fan"), "p1", "2026-12-20", words, []
    )
    assert len(play.attempts) == 8
    assert play.gave_up is False
    assert play.words_solved == 2
    assert res.max_consecutive_misses == 2
    assert res.final_consecutive_misses == 2
