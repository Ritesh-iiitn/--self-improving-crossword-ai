# NewsCrossword AI

**Persona-Aware Self-Improving Multi-Agent Crossword Engine**

NewsCrossword AI is a production-quality Python 3.11+ multi-agent system that constructs daily 9×9 news-based crossword puzzles, simulates three independent player personas with strictly isolated news access, evaluates difficulty against a target band of **5–6 solved words out of 8**, and automatically improves the Creator Agent across **five training rounds** before freezing its configuration for **three unseen final evaluation dates**.

---

## 1. Project Overview

Key guarantees:
- **Deterministic grid construction:** Never asks an LLM to draw the crossword grid. Uses spanning-tree backtracking + constraint satisfaction + NetworkX intersection graph connectivity checks.
- **Strict authoritative validation:** Every exported puzzle passes the unmodified assignment-provided [check_puzzle.py](check_puzzle.py) and matches [sample_puzzle.json](sample_puzzle.json).
- **Strict factual provenance:** Every answer retains its source article's real `title`, `url`, and exact `published_date == news_date`.
- **Zero player leakage:** Players receive a sanitized `PlayerPuzzleView` (clue, length, crossing letter pattern, and persona-filtered news only). Hidden answers, solution grids, source URLs, and unauthorized article bodies are never exposed.
- **No evaluation leakage:** The Creator configuration is frozen during final evaluation (`--mode evaluate`), and overlapping dates with training are rejected automatically.

---

## 2. Architecture

```mermaid
flowchart TD
    A["Historical News Fetcher<br/>(GDELT Doc API + Date-Bounded RSS + Cache)"] --> B["Article Extractor & Classifier<br/>(Trafilatura + BS4 | 6 Categories -> Canonical Topic)"]
    B --> C["Crossword Creator Agent<br/>(Answer Ranking + Pool Fallback + Clue Optimizer)"]
    C --> D["Deterministic 9x9 Grid Engine<br/>(Backtracking CSP + NetworkX Graph + Quality Score)"]
    D --> E["Isolated Player Simulation<br/>(Sports Fan | Entertainment Fan | Current Affairs Fan)"]
    E --> F["Evaluation Engine<br/>(Asymmetric Band Loss + Topic & Difficulty Metrics)"]
    F -->|mode == train| G["Adaptive Strategy Optimizer<br/>(Bounded Multi-Objective Update + SQLite Persist)"]
    G --> H["Validated JSON Export & Experiment Logs"]
    F -->|mode == evaluate (frozen config)| H
```

All single-round execution is orchestrated as a stateful **LangGraph** `StateGraph` (`app/core/orchestrator.py`).

---

## 3. Tech Stack

| Layer | Technology |
|---|---|
| Language | Python 3.11+ |
| LLM Provider | Google Gemini (`google-genai`, structured Pydantic JSON outputs) behind abstract `BaseLLMProvider` |
| Agent Orchestration | LangGraph (`StateGraph`) |
| News Intelligence | GDELT Doc API 2.0, `feedparser` (RSS), `trafilatura`, `requests`, `beautifulsoup4` |
| Validation & Schemas | Pydantic v2 + unmodified `check_puzzle.py` |
| Crossword Engine | Spanning-tree CSP backtracking + NetworkX intersection graph |
| Persistence | SQLite (`data/newscrossword.db`) + JSON exports & JSONL structured logs |
| Testing | Pytest (`tests/`) |

---

## 4. Installation

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

---

## 5. Environment Setup

Copy `.env.example` to `.env` and fill in your Gemini API key:

```bash
cp .env.example .env
```

Important variables:

- `GEMINI_API_KEY`: Primary LLM API key (never hardcoded or committed).
- `GEMINI_MODEL`: Default `gemini-2.5-flash`.
- `LLM_PROVIDER`: `gemini` (default) or `heuristic` (deterministic offline fallback).
- `TRAINING_DATES`: Comma-separated 5 historical ISO dates (`YYYY-MM-DD`).
- `EVALUATION_DATES`: Comma-separated 3 unseen ISO dates (one should be the day before submission).
- `DATABASE_PATH`: SQLite path (`data/newscrossword.db`).

---

## 6. How the Creator Agent Works

1. **Candidate Extraction (`app/news/answer_extractor.py`)**: Extracts single-word answers (3–9 uppercase A–Z letters), removes stopwords/junk, deduplicates, and ranks by news relevance, familiarity, word length preference, crossword placement feasibility, and cross-persona accessibility.
2. **Balanced Selection (`app/agents/creator_agent.py`)**: Picks 8 unique answers balancing `sports`, `entertainment`, and `current_affairs` (`Politics`/`Business`/`Technology` mapped to `current_affairs`).
3. **Grid Construction (`app/crossword/`)**:
   - Strict placement invariants prevent collisions, end-to-end merges, and accidental side-by-side 2-letter runs.
   - Spanning-tree backtracking explores multiple valid connected layouts (with 1–2 word pool fallback for tight letter combinations).
   - NetworkX builds the word-intersection graph to verify a single connected component and compute diameter/compactness.
   - Ranks valid layouts on intersections, compactness, spatial balance, and Across/Down balance.
4. **Clue Optimization**: Generates 3 candidate clues per answer (`direct`, `balanced`, `cryptic_light`), optionally runs LLM semantic evaluation, checks strict non-leakage (`clue_leaks_answer`, stripping all non-letters to match `check_puzzle.py`), factual grounding, readability, and difficulty alignment, then picks the strongest valid clue.

---

## 7. How the Player Agent Works

Three independent personas play the **exact same puzzle** with fresh isolated state (players never learn across rounds):

| Persona | Full Articles | Headlines Only | Consecutive Miss Limit |
|---|---|---|---|
| `sports_fan` | Sports | All other categories | 3 |
| `entertainment_fan` | Entertainment | All other categories | 4 |
| `current_affairs_fan` | Politics, Business, Technology | All other categories | 6 |

Enforcement (`app/players/`):
- `filter_news_for_persona` sets `body_excerpt=None` for headline-only articles.
- `build_player_puzzle_view` strips answers, solution grid, and source URLs.
- A correct guess resets `consecutive_misses = 0` and reveals letters *only* in that persona's private crossing pattern.
- An incorrect or empty guess increments `consecutive_misses += 1`.
- Simulation stops immediately when `consecutive_misses == miss_limit` or all 8 words are attempted.

---

## 8. Optimization Algorithm

Target performance: **5–6 solved words out of 8** for every persona.

Loss function (`app/evaluation/difficulty_analyzer.py`):
- `solved < 5`: $L_p = 1.25 \cdot (5 - s)^2 + 0.35 \cdot \mathbb{I}[\text{gave\_up}]$ (penalizes insufficient accessibility).
- `5 ≤ solved ≤ 6`: $L_p = 0$ (no penalty).
- `solved > 6`: $L_p = (s - 6)^2$ (penalizes excessive ease).
- Combined objective: $L = \sum_p L_p + 0.25 \cdot \text{Var}(\{s_p\})$, balancing all three personas rather than maximizing only the sum.

Adaptive bounded updates (`app/learning/strategy_optimizer.py`) tune:
- `overall_difficulty`, `clue_complexity`, `answer_familiarity`, `clue_hint_directness`, `news_relevance_threshold`
- Per-topic selection weights (`sports`, `entertainment`, `current_affairs`)
- `cross_persona_balance_weight`, `max_words_per_topic`, `preferred_word_length_min/max`
- Learning rate decay once all personas land inside `[5, 6]`.

Every version and `OptimizationRecord` is persisted in SQLite (`creator_configs`, `training_rounds`, `optimization_history`, `evaluation_runs`).

---

## 9. Training Instructions

Live Gemini + GDELT/RSS (requires `GEMINI_API_KEY` in `.env` and internet access):

```bash
python main.py --mode train --rounds 5 --dates 2026-12-20,2026-12-21,2026-12-22,2026-12-23,2026-12-24
```

Offline deterministic dry-run (using the transparently labeled test fixture):

```bash
python main.py --mode train --rounds 5 --llm heuristic --offline-fixture tests/fixtures/sample_news_8days.json
```

---

## 10. Evaluation Instructions

Live unseen-date evaluation (frozen learned config — never updates weights/parameters):

```bash
python main.py --mode evaluate --dates 2026-12-27,2026-12-29,2026-12-31
```

Offline dry-run:

```bash
python main.py --mode evaluate --dates 2026-12-27,2026-12-29,2026-12-31 --llm heuristic --offline-fixture tests/fixtures/sample_news_8days.json
```

Validate all three final exports using the **unmodified** authoritative validator:

```bash
python check_puzzle.py outputs/final-1.json outputs/final-2.json outputs/final-3.json
```

---

## 11. Output Format

Exports in `outputs/final-1.json`, `outputs/final-2.json`, and `outputs/final-3.json` strictly conform to [sample_puzzle.json](sample_puzzle.json):

- `puzzle_id`, `news_date`
- `grid`: 9×9 array of `[A-Z#]`
- `words`: 8 entries with canonical `id`, `direction`, 1-indexed `row`/`col`, `answer`, `clue`, canonical `topic`, and `source` (`title`, `url`, `published_date`)
- `plays`: 3 entries (`sports_fan`, `entertainment_fan`, `current_affairs_fan`) with `attempts`, `gave_up`, and `words_solved`

Additional artifacts:
- `outputs/reports/training-summary.json`
- `outputs/reports/evaluation-summary.json`
- `outputs/reports/<puzzle_id>-report.json` & `<puzzle_id>-optimization.json`
- `logs/experiment.jsonl`

---

## 12. Testing

```bash
pytest -v
```

Covers: 9×9 dimensions, 8 unique words, collision/adjacent-run prevention, NetworkX connectivity, canonical numbering, clue leakage across word boundaries, pool fallback, persona knowledge filtering, no answer/grid/URL leakage, consecutive-miss stop & reset logic, asymmetric loss, bounded optimizer updates, SQLite persistence/reload, anti-leakage evaluation guard, and full 5-round + 3-date end-to-end validation via `check_puzzle.py`.

---

## 13. Design Decisions & Limitations

- **Why spanning-tree backtracking?** Standard single-variable MRV backtracking is incomplete when a word's legal intersecting placements depend on which other words are already placed. Branching across `(word, placement)` pairs touching the current component with a visited-state set preserves completeness up to step/time limits while staying fast on 9×9 grids.
- **Offline fixture verification:** When run in an environment without `GEMINI_API_KEY` or live outbound network access, the system falls back to `HeuristicLLMProvider` and an explicit `--offline-fixture` dataset. Live historical runs should always use `GEMINI_API_KEY` + GDELT/RSS so every article URL is pulled from real published news.
- **Sensitivity of 3-miss streak limit:** Because `sports_fan` gives up after only 3 consecutive misses, small difficulty overshoots can cause sharp score drops—motivating bounded updates and asymmetric loss weighting (`1.25` below 5 vs `1.0` above 6).
- **Additional write-up:** See [docs/ASSIGNMENT_EXPLANATION.md](docs/ASSIGNMENT_EXPLANATION.md) for the one-page summary.

---

## 14. Web Dashboard (Crossword AI Agent Console)

A production-style Next.js 16 + FastAPI + Server-Sent Events (SSE) management & observability dashboard is included in `frontend/` and `app/api/`.

### Quick Start

```bash
chmod +x start_dashboard.sh
./start_dashboard.sh
```

Or run backend and frontend separately:

```bash
# Terminal 1 — FastAPI backend + SSE event stream
source .venv/bin/activate
uvicorn app.api.server:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2 — Next.js 16 dashboard
cd frontend
cp .env.example .env.local
npm install
npm run dev
```

Open `http://localhost:3000` (API docs at `http://127.0.0.1:8000/docs`).

### Dashboard Pages

- **Overview (`/`)** — Live KPIs, active LLM provider/model, creator config snapshot, and SSE-powered agent activity timeline.
- **Agent Workspace (`/agents`)** — Interactive React Flow DAG of all 11 backend stages with animated edges, Start/Stop controls, and right-side detail drawer (input/output JSON, logs, errors, duration, model).
- **Crossword Studio (`/studio`)** — Generate or inspect 9×9 puzzles with an interactive grid, word/cell highlighting, Across/Down clues, source links, authorized solution toggle, and 8-point `check_puzzle.py` validation.
- **Player Simulation (`/simulation`)** — Three isolated persona cards, chronological attempt playback, streak/give-up tracking, and comparison bar chart.
- **Training & Optimization (`/training`)** — 5-round timeline, target 5–6 solved band chart, loss curve, automatic parameter diff cards, and learned config inspector.
- **Analytics (`/analytics`)** — Filtered Recharts visualizations across rounds, personas, topics, clue difficulty, and validation success rate.
- **Evaluation (`/evaluation`)** — Unseen 3-date evaluation launcher (config frozen, anti-leakage enforced), puzzle previews, loss improvement summary, and one-click JSON downloads.
- **News Sources (`/news`)** — Cached live GDELT/RSS articles and explicitly labeled offline fixtures with topic/date/origin filters.
- **Settings (`/settings`)** — Provider & model selection (Groq primary, Gemini, heuristic) and secure server-side `.env` API key updates (never returned to the browser).

