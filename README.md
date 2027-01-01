# NewsCrossword AI

Multi-agent crossword system that turns news articles into 9×9 crosswords (8 connected words), simulates 3 player personas, and adjusts creator parameters across training rounds using an asymmetric target-band loss.

## Architecture

```mermaid
flowchart LR
    subgraph NEWS["News Pipeline"]
        A["GDELT + RSS"] --> B["Trafilatura / BS4"] --> C["Classifier & Ranker"]
    end

    subgraph BUILD["Creator & Grid"]
        C --> D["Creator Agent"] --> E["Spanning-Tree Backtracking + NetworkX"] --> F["Clue Filter"]
    end

    subgraph EVAL["Simulation & Learning"]
        F --> G["3 Personas"] --> H["Band Loss (5-6)"] -->|"train"| I["Optimizer -> SQLite / JSON"]
        H -->|"evaluate (frozen)"| J["outputs/final-1..3.json"]
    end
```

## Tech Stack

- **Backend:** Python 3.11+, FastAPI, SSE (`app/api/server.py`)
- **Orchestration:** LangGraph (`app/core/orchestrator.py`)
- **LLM layer:** `BaseLLMProvider` (`groq` `openai/gpt-oss-120b`, `gemini`, `heuristic`)
- **Grid engine:** Spanning-tree backtracking (`app/crossword/backtracking.py`), NetworkX
- **Storage:** SQLite (`data/newscrossword.db`), `logs/improvement_log.json`
- **Frontend:** Next.js, TypeScript, Tailwind CSS, React Flow, Recharts
- **Validation:** Pydantic v2, `check_puzzle.py`, `pytest`

## Setup & Run

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

```env
LLM_PROVIDER=groq
GROQ_API_KEY=your_api_key
GROQ_MODEL=openai/gpt-oss-120b
DATABASE_PATH=data/newscrossword.db
```

```bash
# Train (5 rounds)
python main.py --mode train --rounds 5 \
  --dates 2026-12-20,2026-12-21,2026-12-22,2026-12-23,2026-12-24

# Evaluate on unseen dates (config frozen)
python main.py --mode evaluate --dates 2026-12-27,2026-12-29,2026-12-31

# Validate exports
python check_puzzle.py outputs/final-1.json outputs/final-2.json outputs/final-3.json

# Tests
pytest -q
```

## Core Code Mechanics

### 1. Persona Isolation & Miss Limits (`app/players/`)

| Persona | Full-Body Topics | Consecutive Miss Cap |
|---|---|---:|
| `sports_fan` | `Sports` | 3 |
| `entertainment_fan` | `Entertainment` | 4 |
| `current_affairs_fan` | `Politics`, `Business`, `Technology` | 6 |

```python
def filter_news_for_persona(articles: list[Article], allowed_topics: set[str]) -> list[Article]:
    filtered: list[Article] = []
    for article in articles:
        if article.topic in allowed_topics:
            filtered.append(article)
        else:
            # Headline-only exposure: strip body text and source URL from player view.
            filtered.append(article.model_copy(update={"body_excerpt": None, "url": None}))
    return filtered
```

### 2. Leakage Check Before Clue Selection (`app/agents/creator_agent.py`)

```python
import re

def has_answer_leakage(clue: str, answer: str, extra_answers: set[str]) -> bool:
    norm_clue = re.sub(r"[^A-Z]", "", clue.upper())
    candidates = {answer.upper(), *(w.upper() for w in extra_answers)}
    return any(word and word in norm_clue for word in candidates)
```

### 3. Learning Mechanism (Loss & Variance)

Target: **5–6 solved words out of 8** per persona.

$$L_p = \begin{cases} 1.25\,(5 - s_p)^2 + 0.35\,\mathbf{1}(\text{gave\_up}), & s_p < 5 \\ 0, & 5 \le s_p \le 6 \\ (s_p - 6)^2, & s_p > 6 \end{cases}$$

$$L = \sum_{p=1}^{3} L_p + 0.25\,\operatorname{Var}(s_1, s_2, s_3)$$

```python
import statistics

def persona_loss(solved: int, gave_up: bool) -> float:
    if solved < 5:
        return 1.25 * (5 - solved) ** 2 + (0.35 if gave_up else 0.0)
    if solved <= 6:
        return 0.0
    return float((solved - 6) ** 2)

def combined_loss(scores: list[int], gave_ups: list[bool]) -> float:
    base = sum(persona_loss(s, g) for s, g in zip(scores, gave_ups))
    variance = statistics.pvariance(scores) if len(scores) > 1 else 0.0
    return base + 0.25 * variance
```

During `--mode evaluate`, `StrategyOptimizer` is bypassed, config updates are blocked, and overlapping train/eval dates are rejected.

### 4. Atomic Improvement Log (`app/learning/improvement_logger.py`)

```python
import json, os, tempfile
from pathlib import Path

def write_improvement_log(path: Path, entries: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=path.parent, prefix=".improvement_", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(entries, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise
```

## Recorded Results

Offline fixture run (`--llm heuristic --offline-fixture tests/fixtures/sample_news_8days.json`, `logs/improvement_log.json`):

| Round | Date | Config | `sports_fan` | `entertainment_fan` | `current_affairs_fan` | Loss | Give-Ups |
|---:|---|---|---:|---:|---:|---:|---:|
| 1 | `2026-12-20` | v2 → v3 | 8 | 8 | 8 | 12.000 | 0 |
| 2 | `2026-12-21` | v3 → v4 | 8 | 8 | 8 | 12.000 | 0 |
| 3 | `2026-12-22` | v4 → v5 | 8 | 8 | 8 | 12.000 | 0 |
| 4 | `2026-12-23` | v5 → v6 | 6 | 6 | 7 | 1.056 | 0 |
| 5 | `2026-12-24` | v6 → v7 | 3 | 5 | 4 | 6.417 | 0 |

Earlier frozen-v6 evaluation (`outputs/final-1..3.json`): losses `1.056`, `2.056`, `2.056` (mean `1.723`, 0 give-ups, all 3 passed `check_puzzle.py`).

## Project Layout

```text
app/
├── agents/      # BaseLLMProvider, Creator & Player agents
├── api/         # FastAPI, SSE EventBus
├── core/        # LangGraph orchestrator, config
├── crossword/   # Backtracking, numbering, NetworkX checks
├── evaluation/  # Loss & round reports
├── learning/    # StrategyOptimizer, atomic logger
├── news/        # GDELT/RSS fetcher, extractor, classifier
├── players/     # Persona isolation & play loop
├── schemas/     # Pydantic models
└── storage/     # SQLite DB & exporters
frontend/      # Next.js dashboard
tests/         # 24 pytest tests
check_puzzle.py
main.py
```

## Limitations

- Persona agents approximate news access and miss limits; they do not substitute for human playtesting.
- Offline fixture runs are tagged separately from cached GDELT/RSS articles and should not be compared directly with live LLM runs.
