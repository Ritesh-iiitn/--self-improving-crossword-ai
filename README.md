# NewsCrossword AI

**Persona-Aware Self-Improving Multi-Agent Crossword Engine & Observability Console**

NewsCrossword AI is an end-to-end AI engineering system that discovers date-specific news, constructs **valid 9×9 crosswords with exactly 8 connected words**, simulates **three isolated player personas**, evaluates their performance against a **5–6 solved-word target band**, and **automatically improves its Creator Agent over 5 training rounds** — all monitored in real time via a **Next.js 16 + FastAPI + Server-Sent Events (SSE)** console.

> **Core Engineering Principle:** Use **LLMs where language creativity matters** (clue phrasing, semantic scoring, topic disambiguation, persona guessing) and **deterministic algorithms where correctness matters** (9×9 backtracking grid layout, connectivity graphs, answer-leakage filtering, streak tracking, bounded optimization, and authoritative validation).

---

## Table of Contents

1. [System Architecture](#1-system-architecture)
2. [End-to-End Multi-Agent Flow](#2-end-to-end-multi-agent-flow)
3. [Data & Persistence Architecture](#3-data--persistence-architecture)
4. [Tech Stack](#4-tech-stack)
5. [Quick Start (CLI & Web Dashboard)](#5-quick-start-cli--web-dashboard)
6. [Environment Variables](#6-environment-variables)
7. [Core Components Explained](#7-core-components-explained)
8. [Self-Improvement & Optimization Math](#8-self-improvement--optimization-math)
9. [Verified Results (Latest Recorded Run)](#9-verified-results-latest-recorded-run)
10. [Dashboard Pages](#10-dashboard-pages)
11. [Testing & Validation](#11-testing--validation)
12. [Project Structure](#12-project-structure)
13. [Key Design Decisions & Limitations](#13-key-design-decisions--limitations)

---

## 1. System Architecture

```mermaid
flowchart TB
    subgraph UI["Frontend — Next.js 16 Agent Console (localhost:3000)"]
        D1["Overview & Live Timeline"]
        D2["Agent Workspace (React Flow DAG)"]
        D3["Crossword Studio (9x9 Interactive Grid)"]
        D4["Player Simulation, Training, Analytics, Eval, News, Settings"]
    end

    subgraph API["API & Real-Time Layer — FastAPI (127.0.0.1:8000)"]
        REST["REST Endpoints (/api/*)"]
        SSE["Server-Sent Events Stream (/api/events)"]
        BUS["Thread-Safe EventBus"]
        BUS --> SSE
    end

    subgraph CORE["Multi-Agent Core — Python 3.11 + LangGraph"]
        NEWS["News Intelligence<br/>GDELT + RSS + Trafilatura + Classifier"]
        CREATOR["Crossword Creator Agent<br/>Answer Ranker + Clue Optimizer"]
        GRID["Deterministic Grid Engine<br/>Spanning-Tree Backtracking + NetworkX"]
        PLAYER["Player Simulation Agent<br/>Sports | Entertainment | Current Affairs"]
        EVAL["Evaluation Engine<br/>Asymmetric Band Loss (Target 5-6)"]
        OPT["Adaptive Optimizer<br/>Bounded Updates + Config Versioning"]
    end

    subgraph LLM["Modular LLM Layer (BaseLLMProvider)"]
        GROQ["Groq (Primary: openai/gpt-oss-120b)"]
        GEMINI["Gemini (Optional: gemini-2.5-flash)"]
        HEUR["Heuristic (Offline Testing Fallback)"]
    end

    subgraph STORE["Persistence & Validation"]
        DB["SQLite (data/newscrossword.db)"]
        IMP["logs/improvement_log.json (Atomic)"]
        JSON["outputs/final-1..3.json"]
        CHK["check_puzzle.py (Unmodified Validator)"]
    end

    UI <-->|HTTP JSON| REST
    SSE -->|Live Agent Events| UI
    REST --> CORE
    CORE -->|Publish Stage Events| BUS
    CREATOR --> LLM
    PLAYER --> LLM
    NEWS --> CREATOR --> GRID --> CHK --> PLAYER --> EVAL
    EVAL -->|"mode == train"| OPT
    OPT --> DB
    OPT --> IMP
    OPT -.->|"Next Round Config"| CREATOR
    EVAL -->|"mode == evaluate (Frozen Config)"| JSON
    CHK --> JSON
```

---

## 2. End-to-End Multi-Agent Flow

Each round executes as a stateful **LangGraph** workflow (`app/core/orchestrator.py`), with a hard conditional gate preventing configuration updates during unseen-date evaluation:

```mermaid
sequenceDiagram
    participant N as News Pipeline
    participant C as Creator Agent
    participant G as Grid Engine + Validator
    participant P as 3 Isolated Personas
    participant E as Evaluator
    participant O as Adaptive Optimizer
    participant S as SQLite + improvement_log.json

    N->>C: Date-verified articles + source metadata
    C->>C: Rank & pick 8 balanced answers
    C->>G: Preferred 8 words + backup pool
    G->>G: Backtracking CSP + NetworkX single-component check
    G-->>C: Best valid 9x9 grid + canonical numbering
    C->>C: Draft 3 clues/word, reject answer leakage, pick best
    C->>P: Sanitized PlayerPuzzleView (NO answers, NO grid, NO URLs)
    Note over P: Fresh isolated state per persona<br/>Sports (limit 3), Entertainment (limit 4), Current Affairs (limit 6)
    P->>E: Recorded attempts + gave_up flags + solved counts
    E->>E: Compute asymmetric band loss + variance
    alt mode == "train"
        E->>O: Round evaluation report
        O->>S: Persist new CreatorConfig version + atomic log entry
    else mode == "evaluate"
        E->>S: Export final-N.json (Config FROZEN, log UNTOUCHED)
    end
```

---

## 3. Data & Persistence Architecture

```mermaid
erDiagram
    CREATOR_CONFIGS ||--o{ TRAINING_ROUNDS : "used_by"
    CREATOR_CONFIGS ||--o{ OPTIMIZATION_HISTORY : "transitions"
    CREATOR_CONFIGS ||--o{ EVALUATION_RUNS : "frozen_during"

    CREATOR_CONFIGS {
        int version PK
        text created_at
        text config_json
        int source_round
    }
    TRAINING_ROUNDS {
        int id PK
        int round_number
        text puzzle_id
        text news_date
        real combined_loss
        real mean_words_solved
    }
    OPTIMIZATION_HISTORY {
        int id PK
        int round_number
        int previous_config_version
        int new_config_version
        real objective_before
        text parameters_changed_json
    }
    EVALUATION_RUNS {
        int id PK
        text puzzle_id
        text news_date
        int config_version
        real combined_loss
        text output_path
    }
```

- **Crash-safe improvement log:** After every training round, `app/learning/improvement_logger.py` atomically writes `logs/improvement_log.json` (temp file + `fsync` + `os.replace`) and upserts by `round_number` so 5 training rounds always contain **exact entries 1–5**.
- **Runtime DB resilience:** `Database.connection()` checks `sqlite_master` and auto-initializes tables if `data/newscrossword.db` is recreated while the FastAPI server is running.

---

## 4. Tech Stack

| Layer | Technology | Role |
|---|---|---|
| Backend Language | Python 3.11+ | Core agents, algorithms, API |
| LLM Providers | Groq (`openai/gpt-oss-120b`), Google Gemini (`google-genai`), Heuristic fallback | Structured JSON clues, semantic checks, guessing |
| Orchestration | LangGraph (`StateGraph`) | Stateful multi-agent pipeline with eval freeze gate |
| News Intelligence | GDELT Doc API 2.0, `feedparser` (RSS), `trafilatura`, `beautifulsoup4` | Historical news discovery & body extraction |
| Grid & Graph Engine | Custom spanning-tree CSP backtracking + NetworkX | 9×9 layout construction & connectivity proofs |
| Validation | Pydantic v2 + unmodified `check_puzzle.py` | Schema, provenance, leakage, and structure checks |
| API & Real-Time | FastAPI + Uvicorn + Server-Sent Events (SSE) | Dashboard backend & live stage streaming |
| Frontend Dashboard | Next.js 16 (App Router), TypeScript, Tailwind CSS v4, React Flow, Recharts, Framer Motion | AI observability & agent console |
| Storage | SQLite + JSON / JSONL | Config versions, rounds, improvement logs, exports |
| Testing | Pytest (`24` passing tests) | Unit, isolation, learning, API, and end-to-end tests |

---

## 5. Quick Start (CLI & Web Dashboard)

### Setup

```bash
cd /Users/riteshsingh/Documents/dubdub
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # Add GROQ_API_KEY and/or GEMINI_API_KEY
```

### Option A — Launch the Web Dashboard (Recommended)

Single command (starts FastAPI on `:8000` and Next.js 16 on `:3000`):

```bash
./start_dashboard.sh
```

Or run in two separate terminals:

```bash
# Terminal 1 — FastAPI Backend (/Users/riteshsingh/Documents/dubdub)
source .venv/bin/activate
uvicorn app.api.server:app --host 127.0.0.1 --port 8000 --reload

# Terminal 2 — Next.js 16 Frontend (/Users/riteshsingh/Documents/dubdub/frontend)
cd frontend && npm run dev
```

Open **`http://localhost:3000`** (OpenAPI docs: **`http://127.0.0.1:8000/docs`**).

### Option B — Run the CLI Pipeline Directly

```bash
# Live 5-round training (Groq + real GDELT/RSS historical news)
python main.py --mode train --rounds 5 \
  --dates 2026-12-20,2026-12-21,2026-12-22,2026-12-23,2026-12-24

# Live 3-date unseen evaluation (frozen config, exports outputs/final-1..3.json)
python main.py --mode evaluate \
  --dates 2026-12-27,2026-12-29,2026-12-31

# Fast offline dry-run (clearly labeled synthetic test fixture)
python main.py --mode train --rounds 5 --llm heuristic --offline-fixture tests/fixtures/sample_news_8days.json
python main.py --mode evaluate --dates 2026-12-27,2026-12-29,2026-12-31 --llm heuristic --offline-fixture tests/fixtures/sample_news_8days.json

# Authoritative validation
python check_puzzle.py outputs/final-1.json outputs/final-2.json outputs/final-3.json
```

---

## 6. Environment Variables

Keys live exclusively in `.env` (gitignored). Never expose API keys in frontend code, browser storage, or API responses.

| Variable | Default | Purpose |
|---|---|---|
| `LLM_PROVIDER` | `gemini` (set `groq` for Groq) | Active provider (`groq`, `gemini`, `heuristic`) |
| `GROQ_API_KEY` | — | Groq API secret (server-side only) |
| `GROQ_MODEL` | `openai/gpt-oss-120b` | Groq inference model |
| `GEMINI_API_KEY` | — | Optional Gemini API secret |
| `GEMINI_MODEL` | `gemini-2.5-flash` | Gemini model |
| `TRAINING_DATES` | `2026-12-20..2026-12-24` | 5 distinct ISO dates for training |
| `EVALUATION_DATES` | `2026-12-27,2026-12-29,2026-12-31` | 3 unseen ISO dates for final evaluation |
| `DATABASE_PATH` | `data/newscrossword.db` | Persistent SQLite database |

---

## 7. Core Components Explained

### News Intelligence Pipeline (`app/news/`)
- **Coalesced GDELT + RSS fallback (`news_fetcher.py`):** Issues **1 combined GDELT query** (avoiding rapid 5-query 429 throttling) and immediately falls back to date-bounded Google News RSS across 5 categories with a 60s GDELT cooldown. Caches real articles locally in `data/news_cache/YYYY-MM-DD.json`.
- **Extraction (`article_extractor.py`):** Trafilatura primary extraction with BeautifulSoup `<article>`/`<p>` fallback and graceful headline-only degradation on paywalls/timeouts.
- **Classification (`news_classifier.py`):** Classifies into 6 internal categories (`Sports`, `Entertainment`, `Politics`, `Business`, `Technology`, `Other`), mapping `{Politics, Business, Technology} → current_affairs` to match `sample_puzzle.json` and `check_puzzle.py`.
- **Answer Ranking (`answer_extractor.py`):** Extracts deduplicated 3–9 letter words retaining exact source provenance (`title`, `url`, `published_date`) and scores news relevance, familiarity, length fit, shared-letter grid feasibility, and cross-persona accessibility.

### Deterministic Crossword Engine (`app/crossword/`)
- Enforces **all** hard constraints before scoring: exact 9×9 shape, 8 unique words ≥3 letters, uppercase `A-Z`/`#`, no end-to-end merges, **no accidental adjacent parallel 2-letter runs**, exact canonical clue numbering, and single-component **NetworkX** connectivity.
- Uses **spanning-tree backtracking** (branching on `(word, placement)` pairs touching the current component + visited-state deduplication) plus a 1–2 word pool fallback for tight letter combinations.
- Ranks valid candidate grids on intersection count, graph diameter/cycles, spatial balance, and Across/Down symmetry.

### Player Simulation & Isolation (`app/players/`)

| Persona | Full Articles | Headlines Only | Give-Up Threshold |
|---|---|---|---:|
| `sports_fan` | Sports | All other topics | 3 consecutive misses |
| `entertainment_fan` | Entertainment | All other topics | 4 consecutive misses |
| `current_affairs_fan` | Politics, Business, Technology | All other topics | 6 consecutive misses |

- `filter_news_for_persona()` enforces `body_excerpt=None` for headline-only topics.
- `build_player_puzzle_view()` omits answers, solution grids, and source URLs (preventing slug leaks).
- Correct guesses reset `consecutive_misses = 0` and reveal letters **only** in that persona's private crossing pattern.

---

## 8. Self-Improvement & Optimization Logic

Target performance: **5 to 6 solved words out of 8** for every persona.

**Step 1 — Penalty per persona (plain English):**

```text
If solved is 5 or 6:
    penalty = 0                         (target zone — perfect)

If solved is LESS than 5 (too hard):
    shortfall = 5 - solved
    penalty   = 1.25 * shortfall * shortfall
    if gave_up:
        penalty = penalty + 0.35        (extra penalty for giving up)

If solved is MORE than 6 (too easy):
    excess  = solved - 6
    penalty = 1.0 * excess * excess
```

**Step 2 — Combined loss across all 3 personas:**

```text
variance   = average of (persona_solved - mean_solved)^2
Total Loss = (sports_penalty + entertainment_penalty + current_affairs_penalty)
             + (0.25 * variance)
```

Example from real **Round 4** (`sports=6, entertainment=6, current_affairs=7`):
- Penalties: `0.00 + 0.00 + 1.00 = 1.00`
- Variance penalty: `0.25 * 0.222 = 0.056`
- **Total Loss = `1.056`**

Why this matters:
- **Asymmetric penalty (`1.25` vs `1.0`)** guards harder against frustrating give-ups than slightly easy puzzles.
- **Variance penalty (`0.25`)** balances all three personas instead of letting one score `8/8` while another stalls at `2/8`.
- **Bounded updates** smoothly adjust `overall_difficulty`, `clue_complexity`, `answer_familiarity`, `clue_hint_directness`, `news_relevance_threshold`, per-topic weights, word-length preferences, `cross_persona_balance_weight`, and `max_words_per_topic` (decaying learning rate once all personas hit `5–6`).

See [docs/ASSIGNMENT_EXPLANATION.md](docs/ASSIGNMENT_EXPLANATION.md#6-learning-mechanism-how-the-creator-improves-automatically) for the full penalty lookup table and worked examples.

---

## 9. Verified Results (Latest Recorded Run)

*(Recorded offline deterministic verification run via `--llm heuristic --offline-fixture tests/fixtures/sample_news_8days.json`, stored in [training-summary.json](outputs/reports/training-summary.json) and [logs/improvement_log.json](logs/improvement_log.json); live Groq + GDELT/RSS runs are configured and ready via `.env`.)*

| Round / Puzzle | Date | Config | `sports_fan` | `entertainment_fan` | `current_affairs_fan` | Combined Loss | Give-Ups |
|---|---|---|---:|---:|---:|---:|---:|
| Train 1 (`train-1`) | `2026-12-20` | v2 → v3 | 8 | 8 | 8 | 12.000 | 0 |
| Train 2 (`train-2`) | `2026-12-21` | v3 → v4 | 8 | 8 | 8 | 12.000 | 0 |
| Train 3 (`train-3`) | `2026-12-22` | v4 → v5 | 8 | 8 | 8 | 12.000 | 0 |
| Train 4 (`train-4`) | `2026-12-23` | v5 → v6 | 6 | 6 | 7 | **1.056** | 0 |
| Train 5 (`train-5`) | `2026-12-24` | v6 → v7 | 3 | 5 | 4 | **6.417** | 0 |

- **Training loss delta (R1 → R5):** `12.000 → 6.417` (**`-5.583`, 46.5% reduction**, zero give-ups).
- **Previously verified unseen evaluation (`outputs/final-1..3.json`, frozen v6, [evaluation-summary.json](outputs/reports/evaluation-summary.json)):** `1.056`, `2.056`, `2.056` (**mean `1.723`**, 0 give-ups, **all 3 `PASS check_puzzle.py`**).

---

## 10. Dashboard Pages

| Route | Page | What You Can Do |
|---|---|---|
| `/` | Overview | Live KPIs, active LLM runtime, creator config snapshot, SSE activity timeline |
| `/agents` | Agent Workspace | Interactive React Flow DAG (11 nodes), Start/Stop controls, slide-out I/O & log inspector |
| `/studio` | Crossword Studio | Generate/inspect 9×9 grids, highlight crossings, toggle Creator solution, verify 8 checks |
| `/simulation` | Player Simulation | 3 isolated persona cards, chronological attempt playback, comparison bar chart |
| `/training` | Training & Optimization | 5-round timeline, 5–6 target band chart, loss curve, exact parameter diffs |
| `/analytics` | Analytics | Filtered Recharts analytics (round, persona, topic, date, difficulty buckets) |
| `/evaluation` | Evaluation | Frozen-config 3-date unseen evaluation runner, baseline vs eval loss, JSON downloads |
| `/news` | News Sources | Filterable live cached vs explicitly labeled fixture articles with external links |
| `/settings` | Settings | Provider/model selection (Groq primary, Gemini, heuristic) and server-side key updates |

---

## 11. Testing & Validation

```bash
# Run full automated test suite (24 tests)
pytest -v

# Validate final exports with unmodified assignment validator
python check_puzzle.py outputs/final-1.json outputs/final-2.json outputs/final-3.json
```

Test coverage includes:
- Crossword 9×9 dimensions, 8 unique words, collision/adjacent-run rejection, NetworkX connectivity, canonical numbering, pool fallback, and word-boundary clue leakage detection.
- 6-category classification & `current_affairs` mapping, candidate provenance, and leaking-clue rejection.
- Persona knowledge isolation (`body_excerpt=None`), zero answer/grid/URL leakage in `PlayerPuzzleView`, exact miss-limit stop (`3/4/6`), and streak reset on correct guess.
- Asymmetric loss function, bounded optimizer updates, SQLite persistence/reload, atomic `logs/improvement_log.json` persistence, anti-leakage evaluation freeze guard, and full 5-round + 3-eval end-to-end tests.

---

## 12. Project Structure

```text
dubdub/
├── app/
│   ├── agents/          # BaseLLMProvider (Groq, Gemini, Heuristic), Creator & Player agents
│   ├── api/             # FastAPI server, thread-safe EventBus (SSE), DashboardRuntime
│   ├── core/            # Settings, structured logging, LangGraph state & orchestrator
│   ├── crossword/       # WordPlacer, spanning-tree backtracking, numbering, NetworkX validator
│   ├── evaluation/      # Score calculator, asymmetric band loss, round report builder
│   ├── learning/        # ConfigManager, FeedbackAnalyzer, StrategyOptimizer, ImprovementLogger
│   ├── news/            # GDELT/RSS fetcher, Trafilatura/BS4 extractor, classifier, ranker
│   ├── players/         # Personas, knowledge filter, isolated guess generator, PlayManager
│   ├── schemas/         # Pydantic v2 models matching sample_puzzle.json
│   └── storage/         # SQLite Database (auto-schema guard), repository, JSON exporter
├── frontend/            # Next.js 16 + TypeScript + Tailwind v4 + React Flow + Recharts UI
├── docs/
│   └── ASSIGNMENT_EXPLANATION.md   # One-page interviewer-ready architecture & design summary
├── logs/
│   ├── experiment.jsonl            # Structured JSONL runtime logs
│   └── improvement_log.json        # Atomic 5-round training improvement history
├── outputs/
│   ├── final-1.json .. final-3.json
│   └── reports/                    # Per-round, training, and evaluation JSON reports
├── tests/                          # 24 pytest tests + offline test fixture
├── check_puzzle.py                 # Unmodified authoritative validator
├── sample_puzzle.json              # Unmodified reference schema
├── main.py                         # CLI entrypoint (--mode train | evaluate)
├── start_dashboard.sh              # One-command launcher for FastAPI + Next.js
└── requirements.txt
```

---

## 13. Key Design Decisions & Limitations

- **Why spanning-tree backtracking?** Standard single-variable MRV backtracking failed on `sample_puzzle.json`'s own 8 words because legal placements *grow* as bridging words enter the grid. Branching over `(word, placement)` pairs touching the current component with a visited-state set fixes completeness cleanly.
- **Why Groq alongside Gemini?** Adding Groq (`openai/gpt-oss-120b`) behind `BaseLLMProvider` gave fast structured JSON inference with zero changes to agent or orchestration code, while keeping Gemini and deterministic heuristic fallback swappable via `.env`.
- **Offline vs. live transparency:** Recorded summary tables above come from an explicit `--offline-fixture` run (clearly tagged `data_origin: "offline_fixture"` in the API and UI) so no fake URLs or fabricated news are ever mixed with live cached GDELT/RSS articles (`data_origin: "live_cache"`).
- **See also:** [docs/ASSIGNMENT_EXPLANATION.md](docs/ASSIGNMENT_EXPLANATION.md) for the concise one-page engineering summary designed for technical interviews.
