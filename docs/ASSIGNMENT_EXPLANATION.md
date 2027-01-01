# NewsCrossword AI — Engineering & Architecture Summary

*A concise, interviewer-ready overview of design decisions, algorithms, learning mechanics, real bugs solved, and verified results.*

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

## 6. Learning Mechanism

The system tunes puzzle difficulty so each persona solves **5–6 words out of 8** without giving up.

### Per-Persona Loss ($L_p$)

After each training round, persona $p$'s difficulty loss is:

$$
L_p =
\begin{cases}
1.25\,(5 - s_p)^2 + 0.35\,\mathbf{1}(\text{gave\_up}), & s_p < 5 \\
0, & 5 \le s_p \le 6 \\
(s_p - 6)^2, & s_p > 6
\end{cases}
$$

- $s_p \in [0, 8]$: number of words solved by persona $p$.
- $\mathbf{1}(\text{gave\_up}) \in \{0, 1\}$: `1` if the persona hit its miss cap and gave up, else `0`.
- **Target band ($5 \le s_p \le 6$):** zero penalty.
- **Too easy ($s_p > 6$):** quadratic penalty $(s_p - 6)^2$ (e.g., $8/8 \implies 4.0$).
- **Too hard ($s_p < 5$):** steeper quadratic penalty $1.25(5 - s_p)^2$ plus a `0.35` give-up penalty.

### Combined Objective ($L$)

$$
L = \sum_{p=1}^{3} L_p + 0.25\,\operatorname{Var}(s_1, s_2, s_3)
$$

where $\operatorname{Var}(s_1, s_2, s_3)$ is the variance across the three personas' solved counts. Adding $0.25 \cdot \operatorname{Var}$ penalizes lopsided outcomes (for example, one persona acing the puzzle while another struggles).

### Automatic Strategy Optimization

After calculating $L$, `StrategyOptimizer` applies bounded updates to:

- `overall_difficulty`
- `clue_complexity`
- `answer_familiarity`
- `clue_hint_directness`
- `news_relevance_threshold`
- Per-topic weights
- Word-length bounds
- `cross_persona_balance_weight`
- `max_words_per_topic`

Every optimization step records:
- Previous configuration & updated configuration
- Persona scores & calculated loss
- Parameters changed & data-based reasons for each change

Saved immediately to `logs/improvement_log.json` and SQLite.

### Evaluation Protection

During `--mode evaluate`:

- Creator configuration updates are disabled (learned config is frozen).
- Training and evaluation dates cannot overlap; any overlap raises an anti-data-leakage error.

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

**Honest takeaway:** Rounds 1–3 were too easy (`loss = 12.000`, since $3 \times (8 - 6)^2 + 0 = 12$). Raising difficulty landed cleanly near target in Round 4 (`6/6/7`, `loss = 1.056`), dipped slightly below target in Round 5 (`3/5/4`, `loss = 6.417`, still 0 give-ups), and the optimizer immediately reversed direction — lowering `overall_difficulty` (`0.771 → 0.721`), boosting `sports` (`0.58 → 0.74`) and `current_affairs` (`0.61 → 0.69`), and raising `cross_persona_balance_weight` (`0.65 → 0.73`). **24/24 automated pytest tests pass.**

---

## 9. Simulated Players vs. Real Humans

- **Prior knowledge:** Humans bring years of idioms, wordplay, and cultural associations beyond one day's news; simulated personas only see the clue, crossing pattern, and permitted articles.
- **Solving strategy:** Humans jump freely between easy anchor clues and revisit skipped entries iteratively; the simulator makes a single affinity-ordered pass.
- **Patience & risk tolerance:** Real players vary dynamically and take educated guesses; simulated personas follow strict deterministic consecutive-miss caps (`3`, `4`, `6`).
- **Ambiguity perception:** Playful wordplay that delights humans can confuse token matchers or zero-shot LLMs differently; real human playtesting remains the final calibration benchmark.
