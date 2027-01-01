# NewsCrossword AI — One-Page Summary

## 1. Key Choices

- **Hybrid AI + deterministic design:** LLMs handle language (clue drafting, semantic scoring, topic tie-breaking, persona guessing); deterministic Python handles correctness (9×9 layout, numbering, answer-leakage filtering, streak rules, optimization).
- **Modular LLM layer (`BaseLLMProvider`):** Supports **Groq (`openai/gpt-oss-120b`)** as primary fast inference, **Gemini (`gemini-2.5-flash`)** as optional provider, and a **heuristic fallback** for deterministic offline testing. All LLM outputs are Pydantic-validated with retries and 429 backoff.
- **Spanning-tree backtracking + NetworkX:** Guarantees valid 9×9 grids with 8 unique connected words, zero conflicting letters, and no accidental 2-letter side-by-side runs (matching the unmodified `check_puzzle.py`). Uses a 1–2 word pool fallback for tight letter sets.
- **News pipeline:** **1 combined GDELT query** (with 60s 429 cooldown fallback to date-bounded Google News RSS), disk caching, Trafilatura + BeautifulSoup extraction, and 6-topic classification mapped to `sample_puzzle.json` canonical topics (`Politics`/`Business`/`Tech → current_affairs`).
- **Feedback-driven optimization + isolation:** LangGraph orchestrates each round with a strict gate that freezes config during `--mode evaluate`. Every training round updates bounded parameters via `StrategyOptimizer`, persists versioned configs in **SQLite**, and writes atomically to **`logs/improvement_log.json`**.
- **Strict player isolation:** Headline-only topics set `body_excerpt=None`; `PlayerPuzzleView` strips answers, solution grids, and source URLs. Correct guesses reset streak to `0` and update only that persona's private crossings.
- **Observability:** FastAPI + SSE event stream feeding a Next.js 16 dashboard (React Flow 11-node graph, interactive 9×9 Crossword Studio, Player Simulation playback, Training & Analytics).

## 2. What I Rejected (and Why)

- **LLM-drawn crossword grids:** Unreliable geometry, colliding letters, disconnected islands, and illegal extra 2-letter runs.
- **Single-variable MRV backtracking:** Incomplete for connected crosswords — legal intersecting placements *grow* once bridging words enter the grid (failed on `sample_puzzle.json`'s own 8 words).
- **Maximizing average solved words:** Lets one persona score `8/8` while another gives up at `2/8`. Replaced with a **5–6 target-band loss + variance penalty**.
- **Manual prompt edits between rounds:** Not reproducible or measurable. Replaced by persistent, bounded numeric parameters updated automatically from round feedback.
- **5 back-to-back GDELT category queries:** Triggered immediate HTTP `429` throttling; coalesced into 1 query + RSS fallback.
- **Modifying `check_puzzle.py`:** Never touched — treated as the authoritative contract.

## 3. What the Creator Learned (5 Training Rounds)

After each round, the optimizer penalizes scores below `5` (`1.25 * (5 - s)^2`, `+0.35` if gave up), gives `0` penalty for `5–6`, penalizes above `6` (`1.0 * (s - 6)^2`), and adds `0.25 * variance` to balance all three personas.

Across the 5 recorded training rounds (`training-summary.json`, offline fixture run):
- **Rounds 1–3 (`8/8` for all 3 personas, too easy):** Raised `overall_difficulty` (`0.520 → 0.758`) and `clue_complexity` (`0.500 → 0.694`), while lowering `clue_hint_directness` (`0.550 → 0.334`) and `answer_familiarity` (`0.600 → 0.427`).
- **Round 4 (`sports=6, entertainment=6, current_affairs=7`):** Landed right next to the target band (`loss = 1.056`); nudged `overall_difficulty` slightly up (`0.758 → 0.771`) and reduced `current_affairs` weight (`0.68 → 0.61`).
- **Round 5 (`sports=3, entertainment=5, current_affairs=4`, 0 give-ups):** Automatically detected overshoot and reversed — lowered `overall_difficulty` (`0.771 → 0.721`), raised `clue_hint_directness` (`0.322 → 0.367`), boosted `sports` (`0.58 → 0.74`) and `current_affairs` (`0.61 → 0.69`), and raised `cross_persona_balance_weight` (`0.65 → 0.73`).

## 4. Did It Improve? (Honest Assessment)

**Yes — measurably on objective loss, with clear room to refine further.**

| Run | Scores (`sports / ent / ca`) | Loss | Give-Ups |
|---|---|---:|---:|
| Train R1 (unoptimized start) | `8 / 8 / 8` | `12.000` | 0 |
| Train R4 (best training round) | `6 / 6 / 7` | **`1.056`** | 0 |
| Train R5 (latest training round) | `3 / 5 / 4` | `6.417` | 0 |
| Unseen Eval 1 (`final-1.json`, frozen v6) | `6 / 6 / 7` | **`1.056`** | 0 |
| Unseen Eval 2 (`final-2.json`, frozen v6) | `7 / 7 / 6` | **`2.056`** | 0 |
| Unseen Eval 3 (`final-3.json`, frozen v6) | `6 / 7 / 7` | **`2.056`** | 0 |

- Training loss fell **`12.000 → 6.417` (-46.5%)** with **0 give-ups**.
- On the 3 unseen evaluation puzzles (earlier frozen v6 snapshot, all **3 `PASS check_puzzle.py`**), mean loss was **`1.723`** (**-85.6%** vs. Round 1 baseline `12.000`, **0 give-ups**).
- **Caveat:** Recorded metrics are from the reproducible offline fixture run (`--llm heuristic --offline-fixture`); live Groq + GDELT/RSS evaluation is wired and ready, and human playtesting has not been run yet.

## 5. Where the Simulated Player Is Unlike a Real Person

- **World knowledge & memory:** Humans draw on years of idioms, pop culture, and wordplay; simulated personas only see the clue, crossing pattern, and that single day's permitted news.
- **Solving strategy:** Humans jump between easy anchors, leave hard clues for later, and revisit them once crossings fill in; the simulator makes one affinity-ordered pass.
- **Patience & guessing behavior:** Real players vary dynamically and take playful educated guesses; simulated personas enforce strict deterministic consecutive-miss caps (`3`, `4`, `6`).
- **Ambiguity & humor:** Wordplay that delights humans can confuse token matchers or zero-shot LLMs differently, so real user calibration remains the final benchmark.
