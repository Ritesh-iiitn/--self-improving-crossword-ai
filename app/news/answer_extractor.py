from __future__ import annotations

import re
from collections import Counter

from app.schemas.news_schema import CandidateAnswer, CanonicalTopic, NewsArticle
from app.schemas.player_schema import CreatorConfig

# Stopwords and low-value journalistic boilerplate unsuitable for crossword answers.
STOPWORDS = {
    "THE", "AND", "FOR", "THAT", "WITH", "FROM", "THIS", "INTO", "OVER", "UNDER",
    "AFTER", "BEFORE", "ABOUT", "AGAIN", "BEING", "BETWEEN", "BOTH", "COULD",
    "WOULD", "SHOULD", "MIGHT", "MUST", "SHALL", "WILL", "HAVE", "HAS", "HAD",
    "WERE", "WAS", "ARE", "NOT", "BUT", "ALL", "ANY", "CAN", "HER", "HIM", "HIS",
    "SHE", "WHO", "WHOM", "WHAT", "WHEN", "WHERE", "WHICH", "WHILE", "THEIR",
    "THERE", "THESE", "THOSE", "THEY", "THEM", "THAN", "THEN", "MORE", "MOST",
    "SOME", "SUCH", "ONLY", "VERY", "ALSO", "JUST", "EVEN", "BACK", "DOWN",
    "UPON", "OUT", "OFF", "ONE", "TWO", "THREE", "FOUR", "FIVE", "SIX", "SEVEN",
    "EIGHT", "NINE", "TEN", "FIRST", "SECOND", "THIRD", "LAST", "NEXT", "HIGH",
    "LOW", "NEW", "OLD", "BIG", "GOOD", "BEST", "WELL", "MANY", "MUCH", "MADE",
    "MAKE", "MAKES", "SAID", "SAYS", "SAY", "TOLD", "NEWS", "REPORT", "REPORTS",
    "YEAR", "YEARS", "MONTH", "WEEK", "DAYS", "TODAY", "MONDAY", "TUESDAY",
    "WEDNESDAY", "THURSDAY", "FRIDAY", "SATURDAY", "SUNDAY", "TIME", "TIMES",
    "PEOPLE", "WORLD", "STATE", "STATES", "OFFICIAL", "GROUP", "COMPANY",
    "ACCORDING", "THROUGH", "DURING", "WITHOUT", "BECAUSE", "AGAINST", "ANOTHER",
    "AROUND", "INCLUDE", "INCLUDES", "INCLUDING", "BECOME", "CALLED", "FOLLOW",
    "FOLLOWS", "RECENT", "LATER", "STILL", "GOING", "LOOK", "HERE", "TAKE", "COME",
    "SHOWS", "NEEDS", "FOUND", "RIGHT", "LEFT", "LONG", "SHORT", "PART", "WORK",
    "USED", "USES", "LIKE", "KNOW", "WANT", "KEEP", "HELP", "LIVE", "TURN", "MOVE",
    "OPEN", "FULL", "REAL", "SURE", "CASE", "FACT", "IDEA", "AREA", "SIDE", "HOME",
    "CITY", "PLAN", "PLANS", "DEAL", "RATE", "LIST", "READ", "MORE", "LESS", "NEAR",
    "ELSE", "EVER", "EACH", "DOES", "DONE", "GAVE", "GIVE", "SEEN", "SEES", "HELD",
    "HOLD", "KNEW", "RUNS", "SETS", "STOP", "WENT", "YOUR", "OURS", "HTTP", "HTTPS",
    "COM", "WWW", "HTML", "BREAKING", "LIVE", "UPDATE", "UPDATES", "VIDEO", "PHOTO",
    "PHOTOS", "OPINION", "WATCH", "CLICK", "SHARE", "STORY", "PRESS", "MEDIA",
    "SOURCE", "EXPERT", "EXPERTS", "ANALYST", "SPOKESMAN",
}

# Persona full-article access rules (canonical topic mapping).
PERSONA_FULL_ACCESS: dict[str, set[CanonicalTopic]] = {
    "sports_fan": {CanonicalTopic.SPORTS},
    "entertainment_fan": {CanonicalTopic.ENTERTAINMENT},
    "current_affairs_fan": {CanonicalTopic.CURRENT_AFFAIRS},
}

TOKEN_RE = re.compile(r"\b[A-Za-z]{3,9}\b")
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")

# Curated domain-informative nouns/concepts that make crisp, fair crossword answers.
STRONG_CROSSWORD_TERMS: set[str] = {
    # Sports
    "WICKET", "MEDAL", "DERBY", "TROPHY", "STADIUM", "STRIKER", "CAPTAIN", "COACH",
    "TENNIS", "CRICKET", "SOCCER", "PENALTY", "INNINGS", "LEAGUE", "FINALS", "MARATHON",
    "SPRINTER", "SPRINT", "RELAY", "BOWLER", "PITCH", "REFEREE", "GOALIE", "TROPHIES",
    "RACKET", "BOXING", "SLALOM", "PODIUM", "GOALS", "MATCH", "PLAYOFF", "JERSEY",
    # Entertainment
    "TRAILER", "ALBUM", "ACTOR", "SINGER", "CINEMA", "SEQUEL", "COMEDY", "CONCERT",
    "OSCAR", "GRAMMY", "DRAMA", "NOVEL", "STAGE", "PREMIERE", "BALLAD", "VINYL",
    "STUDIO", "ARTIST", "SERIES", "THEATRE", "FESTIVAL", "EPISODE", "SONGS", "ENCORE",
    "DEBUT", "DUET", "GUITAR", "OPERA", "CHORUS", "CAST", "SCRIPT", "REVIVAL",
    # Current affairs (Politics / Business / Tech)
    "BUDGET", "MERGER", "TARIFF", "SENATE", "SUMMIT", "BALLOT", "TREATY", "MARKET",
    "BANK", "PROFIT", "REVENUE", "RETAIL", "AIRLINE", "BOND", "EXPORT", "TAXES",
    "DEFICIT", "CHARTER", "MANDATE", "EMBASSY", "BORDER", "CABINET", "COUNCIL", "VOTERS",
    "QUANTUM", "ROBOT", "DRONE", "SENSOR", "CHIP", "CHIPS", "ORBIT", "ROCKET",
    "BATTERY", "SOLAR", "SERVER", "FIBER", "CLOUD", "BROWSER", "SATURN", "PATENT",
    "LASER", "RADAR", "CODE", "CYBER", "MODEM", "PIXEL", "CRYPTO", "SIGNAL",
}


def _find_context_sentence(word: str, text: str, fallback: str) -> str:
    pattern = re.compile(rf"\b{re.escape(word)}\b", re.IGNORECASE)
    for sent in SENTENCE_SPLIT_RE.split(text or ""):
        sent = sent.strip()
        if 20 <= len(sent) <= 280 and pattern.search(sent):
            return sent
    return fallback[:240]


def _vowel_ratio(word: str) -> float:
    return sum(1 for ch in word if ch in "AEIOU") / max(1, len(word))


def _estimate_familiarity(word: str, in_headline: bool, freq: int, is_strong_term: bool) -> float:
    score = 0.40
    if is_strong_term:
        score += 0.28
    if in_headline:
        score += 0.14
    if freq >= 2:
        score += min(0.14, 0.05 * (freq - 1))
    # Favor pronounceable English words with balanced vowels and standard lengths.
    vr = _vowel_ratio(word)
    if 0.28 <= vr <= 0.56:
        score += 0.08
    elif vr < 0.15 or vr > 0.70:
        score -= 0.20
    # Penalize rare Scrabble-heavy endings/clusters or plural-only lookalikes slightly.
    if word.endswith("Q") or word.endswith("J") or "QZ" in word or "JX" in word:
        score -= 0.25
    return max(0.05, min(0.98, score))


def _compute_length_score(length: int, min_pref: int, max_pref: int) -> float:
    if min_pref <= length <= max_pref:
        center = (min_pref + max_pref) / 2.0
        span = max(1.0, (max_pref - min_pref) / 2.0)
        return max(0.65, 1.0 - 0.25 * abs(length - center) / span)
    dist = min(abs(length - min_pref), abs(length - max_pref))
    return max(0.15, 0.65 - 0.22 * dist)


def _estimate_persona_accessibility(
    canonical_topic: CanonicalTopic,
    in_headline: bool,
    familiarity: float,
) -> dict[str, float]:
    """Estimate word accessibility per persona using their exact news-access rule."""
    result: dict[str, float] = {}
    for persona, full_topics in PERSONA_FULL_ACCESS.items():
        if canonical_topic in full_topics:
            # Full article access grants strong visibility even for body-only terms.
            val = 0.55 + 0.40 * familiarity + (0.05 if in_headline else 0.0)
        elif in_headline:
            # Headline-only access: still visible if directly named in headline.
            val = 0.28 + 0.46 * familiarity
        else:
            # Body-only term in another category: harder (requires general knowledge + clue).
            val = 0.12 + 0.36 * familiarity
        result[persona] = round(max(0.05, min(0.99, val)), 3)
    return result


class CandidateAnswerExtractor:
    """Extracts, filters, deduplicates, and ranks crossword-suitable answers with full provenance."""

    def extract_candidates(
        self,
        articles: list[NewsArticle],
        config: CreatorConfig,
        max_candidates: int = 80,
    ) -> list[CandidateAnswer]:
        best_by_word: dict[str, CandidateAnswer] = {}

        for article in articles:
            headline_text = article.title or ""
            body_text = f"{article.summary} {article.full_text}".strip()
            combined = f"{headline_text}. {body_text}"

            headline_words = {w.upper() for w in TOKEN_RE.findall(headline_text)}
            counts = Counter(w.upper() for w in TOKEN_RE.findall(combined))

            for raw_word, freq in counts.items():
                if not (3 <= len(raw_word) <= 9):
                    continue
                if raw_word in STOPWORDS:
                    continue
                # Reject words with no vowels (likely acronyms/junk) except common short forms? Strict for fair crosswords.
                if _vowel_ratio(raw_word) < 0.18:
                    continue
                # Reject obvious repeated-letter gibberish (e.g., AAA, XXX).
                if len(set(raw_word)) <= 1:
                    continue

                in_headline = raw_word in headline_words
                is_strong = raw_word in STRONG_CROSSWORD_TERMS
                # Skip obscure body-only words appearing once unless strongly domain-relevant.
                if not in_headline and not is_strong and freq < 2:
                    continue

                relevance = min(
                    0.98,
                    (0.45 if in_headline else 0.18)
                    + (0.20 if is_strong else 0.0)
                    + min(0.30, freq * 0.07),
                )
                familiarity = _estimate_familiarity(raw_word, in_headline, freq, is_strong)
                length_score = _compute_length_score(
                    len(raw_word),
                    config.preferred_word_length_min,
                    config.preferred_word_length_max,
                )
                # Filter by creator's news relevance threshold (while keeping strong headline terms).
                if relevance < config.news_relevance_threshold and not (in_headline and is_strong):
                    continue

                context = _find_context_sentence(raw_word, combined, headline_text)
                persona_acc = _estimate_persona_accessibility(article.canonical_topic, in_headline, familiarity)

                cand = CandidateAnswer(
                    answer=raw_word,
                    context_sentence=context,
                    source_article_id=article.article_id,
                    source=article.to_source_meta(),
                    detailed_topic=article.detailed_topic,
                    canonical_topic=article.canonical_topic,
                    in_headline=in_headline,
                    news_relevance=round(relevance, 3),
                    familiarity=round(familiarity, 3),
                    length_score=round(length_score, 3),
                    placement_feasibility=0.5,  # Filled in across pool below.
                    overall_score=0.5,
                    persona_accessibility=persona_acc,
                    supporting_text=(body_text[:600] if body_text else headline_text),
                )

                prev = best_by_word.get(raw_word)
                # Keep the strongest provenance (prefer headline appearance and higher relevance).
                if prev is None or (cand.in_headline, cand.news_relevance, cand.familiarity) > (
                    prev.in_headline,
                    prev.news_relevance,
                    prev.familiarity,
                ):
                    best_by_word[raw_word] = cand

        candidates = list(best_by_word.values())
        if not candidates:
            return []

        # Compute placement feasibility from shared-letter overlap across candidate pool.
        letter_freq: Counter[str] = Counter()
        for c in candidates:
            for ch in set(c.answer):
                letter_freq[ch] += 1
        max_pool = max(1, len(candidates))

        ranked: list[CandidateAnswer] = []
        for c in candidates:
            unique_letters = set(c.answer)
            avg_overlap = sum(letter_freq[ch] / max_pool for ch in unique_letters) / max(1, len(unique_letters))
            vr = _vowel_ratio(c.answer)
            vowel_bonus = 0.20 if 0.30 <= vr <= 0.55 else 0.05
            # Medium lengths (4-7) pack far more cleanly in a 9x9 grid than 8-9.
            pack_bonus = 0.22 if 4 <= len(c.answer) <= 7 else (0.12 if len(c.answer) == 3 else 0.05)
            feasibility = max(0.05, min(0.99, 0.58 * avg_overlap + vowel_bonus + pack_bonus))

            topic_w = config.topic_weights.get(c.canonical_topic.value, 1.0)
            # Align familiarity preference inversely with overall_difficulty.
            target_fam = 1.0 - 0.55 * config.overall_difficulty
            fam_alignment = max(0.0, 1.0 - abs(c.familiarity - target_fam) * 1.4)

            # Balance score across all three personas so none are locked out.
            acc_vals = list(c.persona_accessibility.values())
            min_acc = min(acc_vals) if acc_vals else 0.5
            mean_acc = sum(acc_vals) / max(1, len(acc_vals))
            balance_score = config.cross_persona_balance_weight * min_acc + (1.0 - config.cross_persona_balance_weight) * mean_acc

            raw_score = (
                0.24 * c.news_relevance
                + 0.22 * fam_alignment
                + 0.18 * c.length_score
                + 0.18 * feasibility
                + 0.18 * balance_score
            ) * (0.75 + 0.25 * max(0.2, min(1.8, topic_w)))

            ranked.append(
                c.model_copy(
                    update={
                        "placement_feasibility": round(feasibility, 3),
                        "overall_score": round(min(1.0, max(0.0, raw_score)), 4),
                    }
                )
            )

        ranked.sort(key=lambda item: (-item.overall_score, -item.placement_feasibility, item.answer))
        return ranked[:max_candidates]
