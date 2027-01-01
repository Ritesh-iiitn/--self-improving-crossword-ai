from __future__ import annotations

import json
import logging
import re
import time
from abc import ABC, abstractmethod
from collections import Counter
from typing import Literal, Optional

import requests
from pydantic import BaseModel, Field

from app.agents.prompts import (
    build_clue_evaluation_prompt,
    build_clue_generation_prompt,
    build_player_guess_prompt,
    build_topic_classification_prompt,
)
from app.crossword.grid_validator import clue_leaks_answer
from app.schemas.news_schema import CandidateAnswer, DetailedTopic
from app.schemas.player_schema import (
    CreatorConfig,
    GuessDecision,
    PersonaNewsItem,
    PlayerClueView,
)
from app.schemas.puzzle_schema import CandidateClue

logger = logging.getLogger("newscrossword.agents.llm")

# Clean crossword-style definition hints used by the deterministic heuristic provider
# (and as a fallback clue template when Gemini is unavailable). Never contains the answer itself.
DEFINITION_GLOSSARY: dict[str, tuple[str, str]] = {
    "WICKET": ("Key dismissal or target in cricket", "Cricket marker that sealed a tight contest"),
    "MEDAL": ("Podium prize awarded to a top finisher", "Shiny honor claimed in championship play"),
    "DERBY": ("Rivalry showdown between neighboring clubs", "Heated local match on the sports calendar"),
    "TROPHY": ("Cup or prize lifted by champions", "Victory hardware celebrated after a final"),
    "STADIUM": ("Large venue packed with roaring fans", "Open-air arena hosting major matches"),
    "STRIKER": ("Attacking forward tasked with scoring", "Front-line scorer leading the attack"),
    "CAPTAIN": ("Team leader wearing the armband", "On-field skipper guiding the squad"),
    "COACH": ("Tactician directing from the sideline", "Mentor shaping the roster and game plan"),
    "TENNIS": ("Court sport played with rackets and nets", "Grand Slam racket contest"),
    "CRICKET": ("Bat-and-ball game played across overs", "Pitch sport known for runs and bowls"),
    "SOCCER": ("Global football game with two nets", "Pitch match settled by late strikes"),
    "PENALTY": ("Spot kick or infraction ruling", "Costly foul ruling late in play"),
    "INNINGS": ("Batting turn in a match", "Team's spell at the crease"),
    "LEAGUE": ("Organized division of competing teams", "Season-long standings battle"),
    "FINALS": ("Championship-deciding closing round", "Ultimate showdown for the title"),
    "MARATHON": ("Long-distance road race of 26.2 miles", "Grueling endurance footrace"),
    "SPRINTER": ("Explosive short-distance track racer", "Fast lane competitor chasing gold"),
    "SPRINT": ("All-out dash on the track", "Short burst race for the finish line"),
    "TRAILER": ("Short preview clip for an upcoming release", "Advance teaser drawing big online views"),
    "ALBUM": ("Full-length collection of studio tracks", "Long-playing music release from an artist"),
    "ACTOR": ("Performer taking on a scripted role", "Screen star stepping into a spotlight part"),
    "SINGER": ("Vocalist fronting songs or a tour", "Performer headlining arena dates"),
    "CINEMA": ("Big-screen movie world and theaters", "Silver-screen industry drawing crowds"),
    "SEQUEL": ("Follow-up chapter to a hit story", "Second installment continuing the franchise"),
    "COMEDY": ("Lighthearted genre built for laughs", "Crowd-pleasing show rich in humor"),
    "CONCERT": ("Live musical performance for fans", "Ticketed stage gig on a major tour"),
    "OSCAR": ("Golden film statuette sought in Hollywood", "Prestigious movie honor handed out yearly"),
    "GRAMMY": ("Top trophy in recorded music", "Recording industry's coveted prize"),
    "DRAMA": ("Emotional story on screen or stage", "Gripping series built on high stakes"),
    "NOVEL": ("Long work of printed fiction", "Book release adapting to the screen"),
    "PREMIERE": ("First official public screening", "Red-carpet debut unveiling a title"),
    "STUDIO": ("Production house backing a project", "Creative lot greenlighting new releases"),
    "ARTIST": ("Creator behind songs, paint, or stage craft", "Talented maker earning critical praise"),
    "SERIES": ("Multi-episode run on television", "Streaming saga releasing weekly chapters"),
    "THEATRE": ("Live performance venue with a stage", "Playhouse staging evening productions"),
    "FESTIVAL": ("Celebration showcasing films or music", "Annual gathering for cultural premieres"),
    "DEBUT": ("Very first public appearance", "Opening bow in a new role"),
    "BUDGET": ("Annual spending and funding plan", "Fiscal blueprint debated by lawmakers"),
    "MERGER": ("Corporate union combining two firms", "Consolidation deal joining rivals"),
    "TARIFF": ("Tax levied on imported goods", "Border trade duty reshaping prices"),
    "SENATE": ("Upper chamber of a legislature", "Lawmaking body voting on key bills"),
    "SUMMIT": ("High-level meeting of world leaders", "Diplomatic gathering setting joint goals"),
    "BALLOT": ("Paper or digital choice in a vote", "Slip cast during an election"),
    "TREATY": ("Formal pact signed between nations", "International accord ratified by leaders"),
    "MARKET": ("Arena where equities and goods trade", "Financial arena reacting to fresh data"),
    "BANK": ("Institution holding deposits and loans", "Major lender setting borrowing terms"),
    "PROFIT": ("Net financial gain after expenses", "Bottom-line surplus cheered by holders"),
    "REVENUE": ("Total incoming sales before costs", "Top-line income reported quarterly"),
    "RETAIL": ("Consumer storefront sales sector", "Shopper-facing trade tracking demand"),
    "AIRLINE": ("Carrier flying passenger routes", "Aviation firm expanding its network"),
    "EXPORT": ("Goods shipped to foreign buyers", "Outbound shipment boosting trade"),
    "DEFICIT": ("Shortfall when spending tops income", "Gap flagged in fiscal projections"),
    "CHARTER": ("Founding document granting powers", "Formal mandate outlining core rules"),
    "EMBASSY": ("Diplomatic mission in a capital", "Official outpost handling foreign ties"),
    "BORDER": ("Frontier line dividing two nations", "Edge checkpoint central to policy"),
    "CABINET": ("Senior ministers advising a leader", "Executive team steering national policy"),
    "COUNCIL": ("Elected body guiding local affairs", "Assembly debating civic proposals"),
    "QUANTUM": ("Physics frontier powering next-gen computing", "Cutting-edge tech tied to qubits"),
    "ROBOT": ("Programmable machine automating tasks", "Automated helper built for factories"),
    "DRONE": ("Unmanned flying craft guided remotely", "Pilotless aircraft used for surveys"),
    "SENSOR": ("Device detecting light, motion, or heat", "Tiny monitor feeding live data"),
    "CHIP": ("Tiny silicon processor component", "Micro-component vital to modern devices"),
    "CHIPS": ("Silicon processors powering electronics", "Key hardware driving AI data centers"),
    "ORBIT": ("Curved path circled around Earth", "Space trajectory reached after launch"),
    "ROCKET": ("Vehicle boosting payloads skyward", "Launch craft carrying satellites aloft"),
    "BATTERY": ("Rechargeable power pack for devices", "Energy cell crucial for electric transit"),
    "SOLAR": ("Clean energy captured from sunlight", "Panel-based power feeding the grid"),
    "SERVER": ("Back-end computer hosting cloud apps", "Rack machine powering online traffic"),
    "FIBER": ("High-speed optical cable conduit", "Fast broadband strand laid underground"),
    "CLOUD": ("Remote computing network over the web", "Online infrastructure storing big data"),
    "PATENT": ("Legal shield for a new invention", "Exclusive filing protecting fresh tech"),
    "LASER": ("Focused beam of coherent light", "Precision optical tool used in labs"),
    "RADAR": ("Radio system tracking distant craft", "Detection sweep monitoring the skies"),
    "CYBER": ("Prefix tied to digital security threats", "Online realm targeted by hackers"),
    "SIGNAL": ("Transmitted wave carrying information", "Clear pulse sent across a network"),
    "TOUR": ("Multi-stop run of scheduled shows", "Series of road dates across cities"),
    "GOALS": ("Points tallied inside the net", "Decisive tallies lifting the team"),
    "MATCH": ("Head-to-head sporting contest", "Scheduled fixture drawing fans"),
    "AWARD": ("Formal honor for top achievement", "Prize presented on stage"),
    "MOVIE": ("Feature-length motion picture", "Big-screen story debuting Friday"),
    "VOTES": ("Choices tallied on election night", "Ballot counts determining winners"),
    "TRADE": ("Exchange of goods across borders", "Commerce flow tracked by economists"),
    "PLAYOFF": ("Elimination round after regular season", "High-stakes bracket chase"),
    "TAXES": ("Compulsory levies funding public services", "Fiscal duties debated in budgets"),
    "BOND": ("Debt note issued to raise capital", "Fixed-income instrument watched by yields"),
    "CODE": ("Source instructions run by computers", "Software logic shipped by engineers"),
}


class ClueDraftItem(BaseModel):
    text: str = Field(..., min_length=4)
    style: Literal["direct", "balanced", "cryptic_light"] = "balanced"
    estimated_difficulty: float = Field(default=0.5, ge=0.0, le=1.0)


class ClueDraftBatch(BaseModel):
    clues: list[ClueDraftItem] = Field(..., min_length=1, max_length=5)


class ClueEvalItem(BaseModel):
    index: int
    factual_score: float = Field(..., ge=0.0, le=1.0)
    ambiguity_score: float = Field(..., ge=0.0, le=1.0)
    readability_score: float = Field(..., ge=0.0, le=1.0)
    news_relevance_score: float = Field(..., ge=0.0, le=1.0)
    estimated_difficulty: float = Field(..., ge=0.0, le=1.0)


class ClueEvalBatch(BaseModel):
    evaluations: list[ClueEvalItem]


class TopicClassificationOutput(BaseModel):
    topic: Literal["Sports", "Entertainment", "Politics", "Business", "Technology", "Other"]


class BaseLLMProvider(ABC):
    """Abstract LLM provider interface so Gemini can be swapped with any other provider."""

    provider_name: str = "base"

    @abstractmethod
    def generate_candidate_clues(self, candidate: CandidateAnswer, config: CreatorConfig) -> list[CandidateClue]:
        """Generate multiple candidate clues for a single news-backed answer."""

    def evaluate_clues_semantic(
        self,
        answer: str,
        headline: str,
        context: str,
        clues: list[CandidateClue],
        target_difficulty: float,
    ) -> list[CandidateClue]:
        """Optional semantic evaluation pass over candidate clues."""
        return clues

    @abstractmethod
    def generate_player_guess(
        self,
        persona_name: str,
        persona_description: str,
        clue: PlayerClueView,
        accessible_news: list[PersonaNewsItem],
        miss_streak: int,
        miss_limit: int,
    ) -> GuessDecision:
        """Generate an isolated player guess using ONLY permitted clue + news view."""

    def classify_topic(self, title: str, summary: str) -> Optional[DetailedTopic]:
        return None


class GeminiLLMProvider(BaseLLMProvider):
    """Google Gemini API provider using structured Pydantic outputs and retries."""

    provider_name = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str = "gemini-2.5-flash",
        temperature: float = 0.4,
        max_retries: int = 3,
    ) -> None:
        from google import genai
        from google.genai import types

        self._client = genai.Client(api_key=api_key)
        self._types = types
        self.model = model
        self.temperature = temperature
        self.max_retries = max_retries
        self._fallback = HeuristicLLMProvider()

    def _call_structured(self, prompt: str, schema: type[BaseModel], temperature: float | None = None) -> BaseModel:
        last_exc: Optional[Exception] = None
        for attempt in range(self.max_retries):
            try:
                config = self._types.GenerateContentConfig(
                    temperature=self.temperature if temperature is None else temperature,
                    response_mime_type="application/json",
                    response_schema=schema,
                )
                response = self._client.models.generate_content(
                    model=self.model,
                    contents=prompt,
                    config=config,
                )
                text = response.text or ""
                return schema.model_validate_json(text)
            except Exception as exc:
                last_exc = exc
                wait = 1.5 * (attempt + 1)
                logger.warning("Gemini API call failed (attempt %d/%d): %s", attempt + 1, self.max_retries, exc)
                if attempt < self.max_retries - 1:
                    time.sleep(wait)
        raise RuntimeError(f"Gemini call failed after {self.max_retries} attempts: {last_exc}")

    def generate_candidate_clues(self, candidate: CandidateAnswer, config: CreatorConfig) -> list[CandidateClue]:
        prompt = build_clue_generation_prompt(candidate, config)
        try:
            batch = self._call_structured(prompt, ClueDraftBatch, temperature=self.temperature)
            clues = [
                CandidateClue(
                    text=item.text.strip().rstrip("."),
                    style=item.style,
                    difficulty=item.estimated_difficulty,
                )
                for item in batch.clues  # type: ignore[attr-defined]
            ]
            # Always append deterministic safety backup if LLM drafts risk leaking the answer.
            clues.extend(self._fallback.generate_candidate_clues(candidate, config)[:1])
            return clues
        except Exception as exc:
            logger.warning("Falling back to heuristic clue drafts for %s: %s", candidate.answer, exc)
            return self._fallback.generate_candidate_clues(candidate, config)

    def evaluate_clues_semantic(
        self,
        answer: str,
        headline: str,
        context: str,
        clues: list[CandidateClue],
        target_difficulty: float,
    ) -> list[CandidateClue]:
        if len(clues) <= 1:
            return clues
        prompt = build_clue_evaluation_prompt(
            answer=answer,
            headline=headline,
            context=context,
            clues=[c.text for c in clues],
            target_difficulty=target_difficulty,
        )
        try:
            batch = self._call_structured(prompt, ClueEvalBatch, temperature=0.1)
            eval_map = {item.index: item for item in batch.evaluations}  # type: ignore[attr-defined]
            updated: list[CandidateClue] = []
            for idx, clue in enumerate(clues, start=1):
                ev = eval_map.get(idx)
                if ev is None:
                    updated.append(clue)
                    continue
                updated.append(
                    clue.model_copy(
                        update={
                            "factual_score": ev.factual_score,
                            "ambiguity_score": ev.ambiguity_score,
                            "readability_score": ev.readability_score,
                            "news_relevance_score": ev.news_relevance_score,
                            "difficulty": ev.estimated_difficulty,
                        }
                    )
                )
            return updated
        except Exception as exc:
            logger.debug("Skipping semantic clue evaluation due to error: %s", exc)
            return clues

    def generate_player_guess(
        self,
        persona_name: str,
        persona_description: str,
        clue: PlayerClueView,
        accessible_news: list[PersonaNewsItem],
        miss_streak: int,
        miss_limit: int,
    ) -> GuessDecision:
        prompt = build_player_guess_prompt(
            persona_name=persona_name,
            persona_description=persona_description,
            clue=clue,
            accessible_news=accessible_news,
            miss_streak=miss_streak,
            miss_limit=miss_limit,
        )
        try:
            decision = self._call_structured(prompt, GuessDecision, temperature=0.25)
            guess = re.sub(r"[^A-Z]", "", decision.guess.upper())  # type: ignore[attr-defined]
            if guess and len(guess) != clue.length:
                guess = ""
            return GuessDecision(
                word_id=clue.id,
                guess=guess,
                confidence=float(decision.confidence),  # type: ignore[attr-defined]
                reasoning=str(decision.reasoning),  # type: ignore[attr-defined]
                used_full_article=any(item.access_level == "full" for item in accessible_news),
            )
        except Exception as exc:
            logger.warning("Gemini player guess failed for %s (%s); using heuristic fallback: %s", persona_name, clue.id, exc)
            return self._fallback.generate_player_guess(
                persona_name, persona_description, clue, accessible_news, miss_streak, miss_limit
            )

    def classify_topic(self, title: str, summary: str) -> Optional[DetailedTopic]:
        try:
            out = self._call_structured(build_topic_classification_prompt(title, summary), TopicClassificationOutput, temperature=0.0)
            return DetailedTopic(out.topic)  # type: ignore[attr-defined]
        except Exception:
            return None


def _mask_answer_in_text(text: str, answer: str, replacement: str = "this key term") -> str:
    masked = re.sub(rf"\b{re.escape(answer)}\b", replacement, text, flags=re.IGNORECASE)
    # Also remove any accidental adjacent-letter leakage after stripping spaces/punctuation.
    if clue_leaks_answer(masked, answer):
        masked = re.sub(re.escape(answer), replacement, masked, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", masked).strip()


class HeuristicLLMProvider(BaseLLMProvider):
    """Deterministic offline provider for unit tests, dry runs, and fallback resilience.

    Strictly respects player isolation: `generate_player_guess` receives ONLY the
    sanitized `PlayerClueView` and `accessible_news` — never the puzzle answer or grid.
    """

    provider_name = "heuristic"

    def generate_candidate_clues(self, candidate: CandidateAnswer, config: CreatorConfig) -> list[CandidateClue]:
        ans = candidate.answer
        def_direct, def_balanced = DEFINITION_GLOSSARY.get(
            ans,
            (
                f"{candidate.detailed_topic.value} term featured in the day's news",
                f"Notable {candidate.detailed_topic.value.lower()} subject in the report",
            ),
        )
        headline_clean = _mask_answer_in_text(candidate.source.title, ans, "___")
        context_clean = _mask_answer_in_text(candidate.context_sentence, ans, "___")

        # Keep clues crisp and safe against check_puzzle.py's stripped substring leakage test.
        headline_short = " ".join(headline_clean.split()[:10]).rstrip(".,;:")
        context_short = " ".join(context_clean.split()[:12]).rstrip(".,;:")

        direct_clue = f"{def_direct} ({headline_short})"
        if len(direct_clue) > 95 or clue_leaks_answer(direct_clue, ans):
            direct_clue = f"{def_direct} — {candidate.detailed_topic.value} headline"

        balanced_clue = f"{def_balanced}"
        if headline_short and len(headline_short) <= 55 and not clue_leaks_answer(f"{def_balanced}; {headline_short}", ans):
            balanced_clue = f"{def_balanced}; tied to '{headline_short}'"

        cryptic_light = f"In {candidate.detailed_topic.value.lower()} news: {context_short}"
        if len(cryptic_light) > 95 or clue_leaks_answer(cryptic_light, ans):
            cryptic_light = f"Central {candidate.detailed_topic.value.lower()} focus in {candidate.source.published_date} reporting"

        # Add slight difficulty-calibrated phrasing adjustments.
        direct_diff = max(0.18, min(0.50, 0.25 + 0.20 * config.overall_difficulty))
        balanced_diff = max(0.35, min(0.72, 0.32 + 0.45 * config.overall_difficulty))
        subtle_diff = max(0.55, min(0.92, 0.48 + 0.48 * config.overall_difficulty))

        return [
            CandidateClue(text=direct_clue, style="direct", difficulty=round(direct_diff, 3)),
            CandidateClue(text=balanced_clue, style="balanced", difficulty=round(balanced_diff, 3)),
            CandidateClue(text=cryptic_light, style="cryptic_light", difficulty=round(subtle_diff, 3)),
        ]

    def generate_player_guess(
        self,
        persona_name: str,
        persona_description: str,
        clue: PlayerClueView,
        accessible_news: list[PersonaNewsItem],
        miss_streak: int,
        miss_limit: int,
    ) -> GuessDecision:
        """Solve strictly from clue text, known crossing letters, and persona's permitted news."""
        pattern = clue.known_pattern.upper()
        length = clue.length
        clue_lower = clue.clue.lower()
        clue_tokens = set(re.findall(r"[a-z]{3,}", clue_lower))
        if len(pattern) != length:
            pattern = "_" * length

        def matches_pattern(candidate: str) -> bool:
            if len(candidate) != length:
                return False
            return all(p == "_" or p == ch for p, ch in zip(pattern, candidate))

        scores: Counter[str] = Counter()
        full_hit_words: set[str] = set()

        # 1) Score candidate words strictly visible inside this persona's accessible news.
        for item in accessible_news:
            title_words = re.findall(r"[A-Za-z]{3,9}", item.title)
            title_toks = {w.lower() for w in title_words}
            body_text = item.body_excerpt or ""
            body_words = re.findall(r"[A-Za-z]{3,9}", body_text) if item.access_level == "full" else []
            body_toks = {w.lower() for w in body_words}

            # Relevance of this article to the clue text (lexical overlap).
            overlap_title = len(clue_tokens & title_toks)
            overlap_body = len(clue_tokens & body_toks)
            article_rel = overlap_title * 1.4 + overlap_body * 0.6
            # Also match clue style keywords with the article's topic.
            topic_word = item.detailed_topic.value.lower()
            if topic_word in clue_lower or item.canonical_topic.value.replace("_", " ") in clue_lower:
                article_rel += 1.0

            for w in title_words:
                wu = w.upper()
                if matches_pattern(wu) and wu not in clue_tokens:
                    scores[wu] += 1.4 + article_rel * 0.9

            if item.access_level == "full":
                for w in body_words:
                    wu = w.upper()
                    if matches_pattern(wu):
                        scores[wu] += 0.9 + article_rel * 0.85
                        full_hit_words.add(wu)

        # 2) General crossword vocabulary matching clue definitions (no news required, harder clues yield lower score).
        for term, (gloss_a, gloss_b) in DEFINITION_GLOSSARY.items():
            if not matches_pattern(term):
                continue
            gloss_tokens = set(re.findall(r"[a-z]{3,}", f"{gloss_a} {gloss_b}".lower()))
            overlap = len(clue_tokens & gloss_tokens)
            if overlap >= 2:
                # Higher boost if the clue uses direct phrasing from common definitions.
                bonus = 1.6 + 1.15 * overlap
                # Check if the player also has matching full-article news support.
                if term in full_hit_words:
                    bonus += 2.2
                elif term in scores:
                    bonus += 0.9
                scores[term] += bonus
            elif overlap == 1 and pattern.count("_") <= max(1, length // 2):
                scores[term] += 1.1

        # 3) Crossing-letter confidence bonus.
        revealed = length - pattern.count("_")
        if revealed > 0:
            for wu in list(scores.keys()):
                scores[wu] += 0.45 * revealed

        if not scores:
            return GuessDecision(
                word_id=clue.id,
                guess="",
                confidence=0.0,
                reasoning="No matching candidate found in accessible news or clue wording.",
                used_full_article=False,
            )

        best_word, best_score = scores.most_common(1)[0]
        # Require a reasonable evidence threshold; higher clue ambiguity (fewer matches) yields abstention/miss.
        confidence = min(0.98, best_score / 9.5)
        used_full = best_word in full_hit_words
        if best_score < 2.9:
            return GuessDecision(
                word_id=clue.id,
                guess="",
                confidence=round(confidence, 3),
                reasoning=f"Insufficient confidence ({best_score:.2f}) from permitted news and clue.",
                used_full_article=used_full,
            )

        return GuessDecision(
            word_id=clue.id,
            guess=best_word,
            confidence=round(confidence, 3),
            reasoning=f"Matched clue context and {'full article' if used_full else 'headline/definition'} evidence.",
            used_full_article=used_full,
        )


class GroqLLMProvider(BaseLLMProvider):
    """Groq OpenAI-compatible API provider with strict JSON validation, retries, and fallback."""

    provider_name = "groq"
    endpoint_url = "https://api.groq.com/openai/v1/chat/completions"

    def __init__(
        self,
        api_key: str,
        model: str = "openai/gpt-oss-120b",
        temperature: float = 0.4,
        max_retries: int = 3,
        timeout_seconds: int = 45,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.temperature = temperature
        self.max_retries = max_retries
        self.timeout_seconds = timeout_seconds
        self._fallback = HeuristicLLMProvider()
        self._session = requests.Session()
        self._session.headers.update(
            {
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            }
        )

    def _call_structured(self, prompt: str, schema: type[BaseModel], temperature: float | None = None) -> BaseModel:
        schema_json = json.dumps(schema.model_json_schema(), ensure_ascii=False)
        system_msg = (
            "You are a precise structured JSON assistant. "
            "Respond ONLY with valid JSON conforming strictly to this JSON schema:\n"
            f"{schema_json}"
        )
        payload = {
            "model": self.model,
            "temperature": self.temperature if temperature is None else temperature,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_msg},
                {"role": "user", "content": prompt},
            ],
        }
        last_exc: Optional[Exception] = None
        for attempt in range(self.max_retries):
            try:
                resp = self._session.post(self.endpoint_url, json=payload, timeout=self.timeout_seconds)
                if resp.status_code == 429:
                    wait = 2.5 * (attempt + 1)
                    logger.warning("Groq rate-limited (429); backing off %.1fs (attempt %d/%d)", wait, attempt + 1, self.max_retries)
                    time.sleep(wait)
                    continue
                if resp.status_code >= 400:
                    raise RuntimeError(f"Groq HTTP {resp.status_code}: {resp.text[:300]}")
                data = resp.json()
                content = data["choices"][0]["message"]["content"]
                return schema.model_validate_json(content)
            except Exception as exc:
                last_exc = exc
                wait = 1.5 * (attempt + 1)
                logger.warning("Groq API call failed (attempt %d/%d): %s", attempt + 1, self.max_retries, exc)
                if attempt < self.max_retries - 1:
                    time.sleep(wait)
        raise RuntimeError(f"Groq call failed after {self.max_retries} attempts: {last_exc}")

    def generate_candidate_clues(self, candidate: CandidateAnswer, config: CreatorConfig) -> list[CandidateClue]:
        prompt = build_clue_generation_prompt(candidate, config)
        try:
            batch = self._call_structured(prompt, ClueDraftBatch, temperature=self.temperature)
            clues = [
                CandidateClue(
                    text=item.text.strip().rstrip("."),
                    style=item.style,
                    difficulty=item.estimated_difficulty,
                )
                for item in batch.clues  # type: ignore[attr-defined]
            ]
            clues.extend(self._fallback.generate_candidate_clues(candidate, config)[:1])
            return clues
        except Exception as exc:
            logger.warning("Falling back to heuristic clue drafts for %s: %s", candidate.answer, exc)
            return self._fallback.generate_candidate_clues(candidate, config)

    def evaluate_clues_semantic(
        self,
        answer: str,
        headline: str,
        context: str,
        clues: list[CandidateClue],
        target_difficulty: float,
    ) -> list[CandidateClue]:
        if len(clues) <= 1:
            return clues
        prompt = build_clue_evaluation_prompt(
            answer=answer,
            headline=headline,
            context=context,
            clues=[c.text for c in clues],
            target_difficulty=target_difficulty,
        )
        try:
            batch = self._call_structured(prompt, ClueEvalBatch, temperature=0.1)
            eval_map = {item.index: item for item in batch.evaluations}  # type: ignore[attr-defined]
            updated: list[CandidateClue] = []
            for idx, clue in enumerate(clues, start=1):
                ev = eval_map.get(idx)
                if ev is None:
                    updated.append(clue)
                    continue
                updated.append(
                    clue.model_copy(
                        update={
                            "factual_score": ev.factual_score,
                            "ambiguity_score": ev.ambiguity_score,
                            "readability_score": ev.readability_score,
                            "news_relevance_score": ev.news_relevance_score,
                            "difficulty": ev.estimated_difficulty,
                        }
                    )
                )
            return updated
        except Exception as exc:
            logger.debug("Skipping Groq semantic clue evaluation: %s", exc)
            return clues

    def generate_player_guess(
        self,
        persona_name: str,
        persona_description: str,
        clue: PlayerClueView,
        accessible_news: list[PersonaNewsItem],
        miss_streak: int,
        miss_limit: int,
    ) -> GuessDecision:
        prompt = build_player_guess_prompt(
            persona_name=persona_name,
            persona_description=persona_description,
            clue=clue,
            accessible_news=accessible_news,
            miss_streak=miss_streak,
            miss_limit=miss_limit,
        )
        try:
            decision = self._call_structured(prompt, GuessDecision, temperature=0.2)
            guess = re.sub(r"[^A-Z]", "", decision.guess.upper())  # type: ignore[attr-defined]
            if guess and len(guess) != clue.length:
                guess = ""
            return GuessDecision(
                word_id=clue.id,
                guess=guess,
                confidence=float(decision.confidence),  # type: ignore[attr-defined]
                reasoning=str(decision.reasoning),  # type: ignore[attr-defined]
                used_full_article=any(item.access_level == "full" for item in accessible_news),
            )
        except Exception as exc:
            logger.warning("Groq player guess failed for %s (%s); using heuristic fallback: %s", persona_name, clue.id, exc)
            return self._fallback.generate_player_guess(
                persona_name, persona_description, clue, accessible_news, miss_streak, miss_limit
            )

    def classify_topic(self, title: str, summary: str) -> Optional[DetailedTopic]:
        try:
            out = self._call_structured(build_topic_classification_prompt(title, summary), TopicClassificationOutput, temperature=0.0)
            return DetailedTopic(out.topic)  # type: ignore[attr-defined]
        except Exception:
            return None


def build_llm_provider(
    provider_name: str,
    gemini_api_key: str = "",
    gemini_model: str = "gemini-2.5-flash",
    groq_api_key: str = "",
    groq_model: str = "openai/gpt-oss-120b",
    temperature: float = 0.4,
    max_retries: int = 3,
    timeout_seconds: int = 45,
) -> BaseLLMProvider:
    choice = (provider_name or "gemini").strip().lower()
    if choice == "groq":
        if groq_api_key and groq_api_key != "your_groq_api_key_here":
            logger.info("Using GroqLLMProvider (%s)", groq_model)
            return GroqLLMProvider(
                api_key=groq_api_key,
                model=groq_model,
                temperature=temperature,
                max_retries=max_retries,
                timeout_seconds=timeout_seconds,
            )
        logger.warning("GROQ_API_KEY not configured; falling back to HeuristicLLMProvider.")
        return HeuristicLLMProvider()

    if choice == "gemini":
        if gemini_api_key and gemini_api_key != "your_gemini_api_key_here":
            logger.info("Using GeminiLLMProvider (%s)", gemini_model)
            return GeminiLLMProvider(
                api_key=gemini_api_key,
                model=gemini_model,
                temperature=temperature,
                max_retries=max_retries,
            )
        # Auto-select Groq if configured and Gemini key is missing.
        if groq_api_key and groq_api_key != "your_groq_api_key_here":
            logger.info("GEMINI_API_KEY not set; using GroqLLMProvider (%s)", groq_model)
            return GroqLLMProvider(
                api_key=groq_api_key,
                model=groq_model,
                temperature=temperature,
                max_retries=max_retries,
                timeout_seconds=timeout_seconds,
            )
        logger.warning("No LLM API key configured; using HeuristicLLMProvider for offline execution.")
    return HeuristicLLMProvider()
