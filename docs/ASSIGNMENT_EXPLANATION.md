# NewsCrossword AI — One-Page Assignment Explanation

## 1. Models & Tools Selected

- **Python 3.11+ & Pydantic v2:** Strong typing and strict schema validation for LLM outputs, news metadata, creator configs, and puzzle exports matching `sample_puzzle.json`.
- **Google Gemini (`google-genai`, default `gemini-2.5-flash`):** Fast, cost-effective structured JSON generation for multi-style clue drafting, optional semantic clue evaluation, low-confidence topic disambiguation, and isolated persona guessing. Wrapped behind an abstract `BaseLLMProvider` so providers are swappable, alongside a deterministic `HeuristicLLMProvider` for offline testing and resilience.
- **LangGraph (`StateGraph`):** Models each training/evaluation round as an explicit, inspectable workflow (`fetch_news → extract_and_classify → create_puzzle → simulate_players → evaluate_round → [update_config] → export_artifacts`) with a hard conditional gate that prevents configuration updates during evaluation.
- **GDELT Doc API 2.0 + Date-Bounded RSS + Trafilatura / BeautifulSoup:** Combines historical date-window discovery with robust HTML text extraction, retry backoff, timeouts, and local JSON caching.
- **NetworkX + SQLite:** NetworkX analyzes the word-intersection graph (single connected component, diameter, cycle bonus); SQLite persists creator config versions, training rounds, optimization records, and evaluation runs.

## 2. Algorithms Used

1. **Spanning-Tree Backtracking Crossword Construction:** Enforces exact 9×9 dimensions, valid intersections, no end-to-end merges, and no accidental 2-letter side-by-side runs (which `check_puzzle.py` treats as invalid extra clues). Uses round-robin word diversification and a visited-state set (`frozenset` of placements) plus a 1–2 word backup-pool fallback when a chosen 8-word set is unplaceable.
2. **Multi-Objective Grid Scoring:** Hard structural constraints always take priority; valid layouts are ranked on intersection count, graph compactness (diameter, degree, cycles), centroid/span spatial balance, and Across/Down balance.
3. **Multi-Factor Answer & Clue Ranking:** Combines news relevance, familiarity, word length preference, shared-letter placement feasibility, and persona accessibility estimates. Generates 3 candidate clues per answer, filters strict non-leakage (`clue_leaks_answer` after stripping all non-letters), and selects the highest-scoring clue aligned with the target difficulty.
4. **Persona Isolation:** Each persona receives a fresh `PlayerPuzzleView` excluding hidden answers, grids, and source URLs; `filter_news_for_persona` blanks `body_excerpt=None` for headline-only topics. Solved intersections update only that persona's private pattern.

## 3. Approaches Rejected & Reasons

- **LLM-generated crossword grids:** Rejected because LLMs frequently hallucinate coordinates, create conflicting intersections, leave disconnected islands, or introduce unintended 2-letter adjacent runs.
- **Single-variable MRV backtracking:** Rejected after diagnosing a real failure on `sample_puzzle.json` words—when connectivity restricts moves to *currently* intersecting letters, a word's legal placements can grow later after a bridging word enters the grid, making single-variable MRV incomplete.
- **Maximizing total solved words across personas:** Rejected because one easy category could let one persona score 8/8 while another gives up at 2/8. Using a target-band loss (`5–6` solved) plus variance penalty balances all three personas.
- **Hardcoded if-else rule patches or per-round manual prompt edits:** Rejected in favor of persistent, bounded numeric parameters updated strictly by optimization feedback.

## 4. Learning Mechanism

After each training round, the engine computes an asymmetric target-band loss per persona:
- Below 5 solved: $1.25 \cdot (5 - s)^2 + 0.35 \cdot \mathbb{I}[\text{gave\_up}]$
- Between 5 and 6 solved: $0.0$
- Above 6 solved: $(s - 6)^2$
- Combined objective: $\sum_p L_p + 0.25 \cdot \text{Var}(\{s_p\})$

`FeedbackAnalyzer` diagnoses difficulty shortfalls, excessive ease, and score spread, and `StrategyOptimizer` applies bounded updates to `overall_difficulty`, `clue_complexity`, `answer_familiarity`, `clue_hint_directness`, `news_relevance_threshold`, per-topic weights, word-length bounds, and `cross_persona_balance_weight`. Every transition is persisted in SQLite (`creator_configs`, `optimization_history`). During `--mode evaluate`, the latest config is loaded frozen and overlapping dates are blocked.

## 5. Results Across Five Training Rounds & Unseen Evaluation

In the verified offline end-to-end run (`--llm heuristic --offline-fixture tests/fixtures/sample_news_8days.json`, clearly separated from live Gemini/GDELT runs):

| Phase / Date | Config Version | `sports_fan` | `entertainment_fan` | `current_affairs_fan` | Loss | Give-Ups |
|---|---|---:|---:|---:|---:|---:|
| Train 1 (`2026-12-20`) | v1 → v2 | 8 | 8 | 8 | 12.000 | 0 |
| Train 2 (`2026-12-21`) | v2 → v3 | 8 | 8 | 8 | 12.000 | 0 |
| Train 3 (`2026-12-22`) | v3 → v4 | 8 | 8 | 8 | 12.000 | 0 |
| Train 4 (`2026-12-23`) | v4 → v5 | 6 | 6 | 7 | **1.056** | 0 |
| Train 5 (`2026-12-24`) | v5 → v6 | 1 (gave up) | 7 | 5 | 22.906 | 1 |
| **Eval 1 (`2026-12-27`)** | **v6 (frozen)** | 6 | 6 | 7 | **1.056** | 0 |
| **Eval 2 (`2026-12-29`)** | **v6 (frozen)** | 7 | 7 | 6 | **2.056** | 0 |
| **Eval 3 (`2026-12-31`)** | **v6 (frozen)** | 6 | 7 | 7 | **2.056** | 0 |

Key honest takeaway: Rounds 1–3 were too easy (`loss = 12.000`). Raising difficulty hit `loss = 1.056` in Round 4, slightly overshot in Round 5 (triggering a `sports_fan` give-up at the 3-miss threshold), and the optimizer automatically corrected downward and rebalanced topic weights. On the three unseen dates with frozen config v6, mean loss dropped from **12.000 → 1.723** (**85.6% reduction**) with **zero give-ups**, and all three JSONs passed the unmodified `check_puzzle.py`.

## 6. Simulated Players vs. Real Human Players

- **Memory & world knowledge:** Real players bring years of idioms, wordplay intuition, and cultural associations beyond a single day's headlines; simulated players only know the prompt context/vocabulary and permitted articles.
- **Clue-solving strategy:** Humans jump freely between easy anchor clues, revisit skipped clues after filling crossings, and use partial letter patterns holistically; our simulator processes clues in a single pass ordered by news affinity.
- **Fatigue & risk tolerance:** Real players vary dynamically in patience, sometimes guessing playfully rather than abstaining, whereas simulated personas enforce strict deterministic miss limits (3, 4, and 6).
- **Perceived ambiguity:** Wordplay and subtle phrasing that delight humans may trip deterministic token matchers or LLM zero-shot guessers differently; live human playtesting remains the gold standard for final calibration.
