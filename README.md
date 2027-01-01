# NewsCrossword AI — Engineering & Architecture Summary

*A concise, interviewer-ready overview of design decisions, algorithms, learning mechanics, real bugs solved, and verified results.*

> Looking for the concise reviewer sheet? See **[ONE_PAGE_SUMMARY.md](ONE_PAGE_SUMMARY.md)**.

---

## 1. The Problem in One Sentence

Build a multi-agent AI system that turns **real daily news** into a **valid 9×9 connected crossword (8 unique words)**, simulates **3 differently informed player personas**, and **automatically tunes puzzle difficulty toward 5–6 solved words per persona** across 5 training rounds — without manual prompt edits or evaluation leakage.

---

## 2. High-Level Architecture

```mermaid
flowchart LR
    subgraph INPUT["1. News Intelligence"]
        A["GDELT (1 coalesced query)<br/>+ Google News RSS fallback"] --> B["Trafilatura + BS4<br/>Extraction"]
        B --> C["6-Topic Classifier<br/>+ Answer Ranker"]
    end

    subgraph BUILD["2. Creator & Grid Engine"]
        C --> D["Crossword Creator<br/>(8 balanced words)"]
        D --> E["Deterministic CSP<br/>Backtracking + NetworkX"]
        E --> F["Multi-Clue Generator<br/>+ Leakage Filter"]
    end

    subgraph SIM["3. Isolated Evaluation"]
        F --> G["3 Fresh Personas<br/>(No answers / grid / URLs)"]
        G --> H["Asymmetric Loss<br/>Target: 5-6 solved"]
    end

    subgraph LEARN["4. Self-Improvement Loop"]
        H -->|"mode == train"| I["Bounded Optimizer<br/>+ SQLite + improvement_log.json"]
        I -.->|"Next round config"| D
        H -->|"mode == evaluate<br/>(frozen config)"| J["outputs/final-1..3.json<br/>PASS check_puzzle.py"]
    end
```

**Production observability layer:** A **FastAPI + Server-Sent Events (SSE)** backend (`app/api/`) streams live stage status, inputs/outputs, and logs to a **Next.js 16 + React Flow + Recharts** dashboard (`frontend/`).

---

## 3. Core Engineering Trade-Offs & Models Selected

| Decision | Choice Made | Why |
|---|---|---|
| **LLM vs. Algorithms** | Hybrid (LLM for language, algorithms for structure) | LLMs hallucinate grid coordinates, create illegal 2-letter side-by-side runs, or disconnect components. Deterministic backtracking guarantees 100% validity. |
| **LLM Provider Layer** | Abstract `BaseLLMProvider` (`Groq` `openai/gpt-oss-120b` primary, `Gemini` optional, `Heuristic` offline) | Swappable without touching agent logic; structured JSON outputs validated via Pydantic v2 with retries & 429 backoff. |
| **Orchestration** | LangGraph `StateGraph` | Explicit, auditable node transitions with a hard conditional gate that freezes config during `--mode evaluate`. |
| **News Discovery** | 1 combined GDELT query + 60s cooldown fallback to date-bounded Google News RSS | Firing 5 separate GDELT queries back-to-back triggered `429` throttling; coalescing cut pressure 5× and pulled 30 real `2026-12-27` articles in 12.97s. |
| **Persistence** | SQLite + atomic `logs/improvement_log.json` | SQLite tracks versioned configs and runs (auto-recreating tables if deleted at runtime); improvement logs use temp-file + `fsync` + `os.replace` so mid-run stops never corrupt progress. |

---

## 4. Algorithms & Isolation Guarantees

1. **Spanning-Tree Backtracking (`app/crossword/backtracking.py`)**
   - Enforces exact 9×9 dimensions, valid intersections, no end-to-end merges, and **no unintended adjacent parallel runs** (which `check_puzzle.py` parses as extra invalid clues).
   - Uses round-robin word diversification across remaining words + a visited-state `frozenset` + a 1–2 word pool fallback for tight letter combinations.
   - **NetworkX** verifies a single connected component and scores valid layouts on intersections, diameter, cycles, spatial balance, and Across/Down balance.
2. **Clue Quality & Anti-Leakage (`app/agents/creator_agent.py`)**
   - Generates 3 candidate clues per answer (`direct`, `balanced`, `cryptic_light`), optionally runs LLM semantic scoring, strips all non-letters to mirror `check_puzzle.py`'s substring leakage test (catching cross-word leaks like `"saw a red"` for `WAR`), and picks the strongest valid clue.
3. **Strict Player Isolation (`app/players/`)**
   - `Sports Fan` (full Sports, limit 3) | `Entertainment Fan` (full Entertainment, limit 4) | `Current Affairs Fan` (full Politics/Business/Tech, limit 6).
   - Headline-only articles explicitly set `body_excerpt=None`. `PlayerPuzzleView` strips answers, solution grids, and source URLs. Correct guesses reset streak to `0` and update only that persona's private crossing pattern.

---

## 5. Approaches Rejected (and Why)

- **LLM-drawn crossword grids:** Unreliable geometry, conflicting crossings, disconnected islands.
- **Single-variable MRV backtracking:** Incomplete for connected crosswords — a word's legal intersecting placements *grow* when bridging words enter the grid later. Caught directly when testing `sample_puzzle.json`'s own 8 words!
- **Maximizing average score across personas:** Allows one persona to score 8/8 while another hits its miss limit and gives up. Target-band loss (`5–6`) + variance penalty balances all three.
- **Manual prompt tweaking between rounds:** Replaced by persistent bounded numeric parameters updated strictly by optimization feedback.

---

## 6. Learning Mechanism (How the Creator Improves Automatically)

The goal after every training round is simple: **get all three personas to solve 5 or 6 words out of 8** (not too hard, not too easy, and fair across personas).

```mermaid
flowchart LR
    A["1. Simulate 3 Personas<br/>(Sports, Entertainment, Current Affairs)"] --> B["2. Compute Loss Score<br/>(Penalty if solved < 5 or > 6)"]
    B --> C["3. Diagnose Problem<br/>(Too easy? Too hard? Unbalanced?)"]
    C --> D["4. Bounded Parameter Update<br/>(Small safe steps, never jumps wildly)"]
    D --> E["5. Save New Config Version<br/>(SQLite + logs/improvement_log.json)"]
    E -.->|"Used in next round"| A
```

### Step 1: Penalty Score per Persona (Target = 5 to 6 solved words)

Instead of hard-to-read math notation, here is the exact rule in plain English:

```text
If a persona solves 5 or 6 words:
    Penalty = 0                              (perfect zone — no change needed)

If a persona solves LESS than 5 words (too hard):
    shortfall = 5 - words_solved
    Penalty   = 1.25 * (shortfall * shortfall)
    If the persona also gave up:
        Penalty = Penalty + 0.35             (extra penalty for frustration)

If a persona solves MORE than 6 words (too easy):
    excess  = words_solved - 6
    Penalty = 1.0 * (excess * excess)
```

**Quick lookup table:**

| Words Solved | Status | Penalty (no give-up) | Penalty (with give-up) |
|---:|---|---:|---:|
| 8 / 8 | Too easy | `4.00` | — |
| 7 / 8 | Slightly easy | `1.00` | — |
| **6 / 8** | **Target zone** | **`0.00`** | — |
| **5 / 8** | **Target zone** | **`0.00`** | — |
| 4 / 8 | Slightly hard | `1.25` | `1.60` |
| 3 / 8 | Too hard | `5.00` | `5.35` |
| 2 / 8 | Way too hard | `11.25` | `11.60` |
| 1 / 8 | Way too hard | `20.00` | `20.35` |

### Step 2: Total Combined Loss (Balances All 3 Personas)

```text
average_score = (sports_solved + entertainment_solved + current_affairs_solved) / 3

variance = average of (each_persona_score - average_score)^2

Total Loss = (Sports Penalty + Entertainment Penalty + Current Affairs Penalty)
             + (0.25 * variance)
```

*Why add `0.25 * variance`?* So the system cannot "cheat" by making one persona solve `8/8` and another solve `2/8` just to keep the average near `5`.

### Worked Example (Real Numbers From Round 4 & Round 5)

- **Round 4 (`sports=6, entertainment=6, current_affairs=7`):**
  - Penalties: `0.00 + 0.00 + 1.00 = 1.00`
  - Variance: `0.222` → `0.25 * 0.222 = 0.056`
  - **Total Loss = `1.056`** *(almost ideal — only nudges difficulty up slightly: `0.758 → 0.771`)*
- **Round 5 (`sports=3, entertainment=5, current_affairs=4`, zero give-ups):**
  - Penalties: `5.00 + 0.00 + 1.25 = 6.25`
  - Variance: `0.667` → `0.25 * 0.667 = 0.167`
  - **Total Loss = `6.417`** *(too hard — automatically lowers difficulty `0.771 → 0.721`, boosts `sports` and `current_affairs` topic weights, and increases balance weight `0.65 → 0.73`)*

### Step 3: How Parameters Are Updated (Bounded, Automatic Steps)

After calculating the loss, `FeedbackAnalyzer` measures whether the round was overall **too easy** (positive error) or **too hard** (negative error) and `StrategyOptimizer` applies **small, clamped updates** (multiplied by `learning_rate = 0.18` so parameters never swing wildly):

| What Happened? | How the Creator Adapts Automatically |
|---|---|
| Personas solved **> 6** (too easy) | Raises `overall_difficulty` & `clue_complexity`; lowers `clue_hint_directness` & `answer_familiarity` |
| Personas solved **< 5** (too hard) | Lowers `overall_difficulty` & `clue_complexity`; raises `clue_hint_directness`, `answer_familiarity`, and `news_relevance_threshold` |
| **One specific persona** struggled or breezed through | Adjusts **only that persona's topic weight** (`sports`, `entertainment`, or `current_affairs`) |
| **Score spread >= 2** across personas | Increases `cross_persona_balance_weight` (and caps `max_words_per_topic` if spread >= 4) |
| **All 3 personas hit 5–6** | Reduces `learning_rate` (×0.85) to stabilize and lock in good settings |

- Every update is saved immediately to **SQLite** and **`logs/improvement_log.json`** (before config, after config, exact deltas, and plain-English reason).
- During **`--mode evaluate`**, the optimizer is **completely disabled** — the learned config stays frozen and overlapping training dates are blocked.

### What I Implemented for Optimization

Instead of manually tweaking prompts after each round, I built a **feedback-driven adaptive optimization loop**:

1. **Mathematical objective:** Asymmetric loss penalizing puzzles that are too easy or too hard, targeting **5–6 solved words out of 8** per persona.
2. **Balanced persona performance:** Variance penalty prevents improving the average score at the expense of one struggling persona.
3. **Automatic parameter tuning:** After every training round, `StrategyOptimizer` adjusts: overall difficulty, clue complexity & directness, answer familiarity, news relevance threshold, topic weights, word-length bounds, and max words per topic.
4. **Bounded updates:** All parameter steps are clamped within predefined limits to prevent instability.
5. **Persistent learning:** Every round's scores, loss, parameter diffs, and reasons are stored in **SQLite** and **`logs/improvement_log.json`**.
6. **Evaluation isolation:** Learned config is frozen during final evaluation so unseen test data never influences optimization.

**Key engineering separation:** Creator generates → Players evaluate → Evaluator scores loss → Optimizer updates Creator config — modular, measurable, and fully automatic with zero prompt edits between rounds.

> *"I implemented a feedback-driven optimization loop using an asymmetric loss function. Instead of maximizing the average number of solved words, I targeted 5–6 solved words per persona and introduced a variance penalty to maintain balanced difficulty. After each training round, my `StrategyOptimizer` analyzes persona-level performance and applies bounded updates to parameters such as clue complexity, answer familiarity, topic weights, and overall difficulty. Every change is persisted with its reason, making the learning process traceable. I also implemented evaluation-mode protection so the system cannot modify its learned configuration using unseen evaluation data."*

---

## 7. Real Bugs Diagnosed & Fixed

1. **Incomplete MRV backtracking:** Failed on `sample_puzzle.json` words when a bridging word hadn't been placed yet → solved by spanning-tree `(word, placement)` branching + visited-state pruning.
2. **GDELT `429` burst throttling:** 5 rapid topic queries stalled fetching → solved with 1 coalesced query + immediate 60s cooldown fallback to date-bounded RSS.
3. **Groq model deprecation:** `llama-3.3-70b-versatile` returned `404` on the active account → inspected `/openai/v1/models` and switched to verified `openai/gpt-oss-120b`.
4. **Runtime SQLite deletion crash:** Deleting `data/newscrossword.db` while `uvicorn` ran caused `no such table` → added automatic schema re-initialization check inside `Database.connection()`.
5. **Tailwind v4 CSS warning in Next.js 16:** `@theme inline` passed through uncompiled (`21K` CSS) → added `@tailwindcss/postcss` + `postcss.config.mjs`, emitting full compiled CSS (`51K`, 0 warnings).

---

## 8. Verified Results Across 5 Training Rounds & Unseen Evaluation

*(Latest recorded offline verification run via `--llm heuristic --offline-fixture tests/fixtures/sample_news_8days.json`, matching `outputs/reports/training-summary.json` and `logs/improvement_log.json`.)*

| Phase / Date | Config | `sports_fan` | `entertainment_fan` | `current_affairs_fan` | Loss | Give-Ups |
|---|---|---:|---:|---:|---:|---:|
| Train 1 (`2026-12-20`) | v2 → v3 | 8 | 8 | 8 | 12.000 | 0 |
| Train 2 (`2026-12-21`) | v3 → v4 | 8 | 8 | 8 | 12.000 | 0 |
| Train 3 (`2026-12-22`) | v4 → v5 | 8 | 8 | 8 | 12.000 | 0 |
| Train 4 (`2026-12-23`) | v5 → v6 | 6 | 6 | 7 | **1.056** | 0 |
| Train 5 (`2026-12-24`) | v6 → v7 | 3 | 5 | 4 | **6.417** | 0 |
| **Eval 1 (`2026-12-27`)*** | v6 (frozen) | 6 | 6 | 7 | **1.056** | 0 |
| **Eval 2 (`2026-12-29`)*** | v6 (frozen) | 7 | 7 | 6 | **2.056** | 0 |
| **Eval 3 (`2026-12-31`)*** | v6 (frozen) | 6 | 7 | 7 | **2.056** | 0 |

*\*Unseen evaluation snapshots are from the earlier CLI run using frozen config v6 (`outputs/final-1..3.json`, all 3 `PASS check_puzzle.py`, mean loss `1.723`, 0 give-ups). Re-running `--mode evaluate` after the latest v7 training run will refresh them cleanly.*

**Honest takeaway:** Rounds 1–3 were too easy (`loss = 12.000`). Raising difficulty landed cleanly near target in Round 4 (`6/6/7`, `loss = 1.056`), dipped slightly below target in Round 5 (`3/5/4`, `loss = 6.417`, still 0 give-ups), and the optimizer immediately reversed direction — lowering `overall_difficulty` (`0.771 → 0.721`), boosting `sports` (`0.58 → 0.74`) and `current_affairs` (`0.61 → 0.69`), and raising `cross_persona_balance_weight` (`0.65 → 0.73`). **24/24 automated pytest tests pass.**

---

## 9. Simulated Players vs. Real Humans

- **Prior knowledge:** Humans bring years of idioms, wordplay, and cultural associations beyond one day's news; simulated personas only see the clue, crossing pattern, and permitted articles.
- **Solving strategy:** Humans jump freely between easy anchor clues and revisit skipped entries iteratively; the simulator makes a single affinity-ordered pass.
- **Patience & risk tolerance:** Real players vary dynamically and take educated guesses; simulated personas follow strict deterministic consecutive-miss caps (`3`, `4`, `6`).
- **Ambiguity perception:** Playful wordplay that delights humans can confuse token matchers or zero-shot LLMs differently; real human playtesting remains the final calibration benchmark.
