# NewsCrossword AI

An AI-powered, news-driven crossword system with autonomous Creator and Player agents. It generates valid 9×9 crosswords containing exactly 8 connected words, simulates three player personas, and improves puzzle difficulty through five automatic training rounds.

## Features

- Fetches real news using GDELT and Google News RSS.
- Extracts and classifies news articles.
- Generates crossword clues and selects 8 unique words.
- Uses deterministic backtracking and NetworkX for valid grid construction.
- Simulates three personas:
  - Sports Fan
  - Entertainment Fan
  - Current Affairs Fan
- Automatically adjusts difficulty based on player performance.
- Stores training history in SQLite and `logs/improvement_log.json`.
- Supports frozen evaluation on unseen news dates.
- Includes a Next.js dashboard with live agent monitoring.

## Architecture

```text
News Sources
    |
Article Extraction
    |
News Classification
    |
Answer & Clue Generation
    |
Crossword Creator
    |
Grid Generator & Validator
    |
Three Player Personas
    |
Performance Evaluation
    |
Strategy Optimizer
    |
Updated Creator Configuration
```

## Learning Mechanism

The target is 5–6 solved words out of 8 for each persona.

For persona `p`, let `s` be the number of solved words:

```text
If s < 5:
    Lp = 1.25 * (5 - s)^2 + 0.35 * gave_up

If 5 <= s <= 6:
    Lp = 0

If s > 6:
    Lp = (s - 6)^2
```

The combined objective is:

```text
L = Sum(Lp) + 0.25 * Var(s1, s2, s3)
```

The variance penalty encourages balanced performance across all three personas.

After each training round, the optimizer updates difficulty-related parameters and records the changes in the improvement log.

## Tech Stack

- **Backend:** Python, FastAPI
- **Frontend:** Next.js, TypeScript, Tailwind CSS
- **AI:** Groq API, optional Gemini provider
- **Agents:** LangGraph
- **Database:** SQLite
- **Algorithms:** Backtracking, CSP, NetworkX
- **News:** GDELT, Google News RSS
- **Validation:** Pydantic, pytest

## Project Structure

```text
news-crossword-ai/
├── app/
│   ├── agents/
│   ├── news/
│   ├── crossword/
│   ├── players/
│   ├── evaluation/
│   ├── learning/
│   ├── schemas/
│   ├── storage/
│   └── api/
├── frontend/
├── data/
├── outputs/
├── logs/
├── tests/
├── check_puzzle.py
├── main.py
├── requirements.txt
├── .env.example
└── README.md
```

## Setup

```bash
git clone <repository-url>
cd news-crossword-ai

python -m venv .venv
source .venv/bin/activate

pip install -r requirements.txt
```

Create a `.env` file:

```env
LLM_PROVIDER=groq
GROQ_API_KEY=your_api_key
GROQ_MODEL=openai/gpt-oss-120b
```

## Run

Train the creator using five news dates:

```bash
python main.py --mode train
```

Generate final puzzles using the frozen configuration:

```bash
python main.py --mode evaluate
```

Run the dashboard:

```bash
cd frontend
npm install
npm run dev
```

## Validation

Validate each final puzzle:

```bash
python check_puzzle.py outputs/final-1.json
python check_puzzle.py outputs/final-2.json
python check_puzzle.py outputs/final-3.json
```

## Training & Evaluation

The system performs five training rounds. After each round, it evaluates all three personas and automatically adjusts creator parameters.

The evaluation mode freezes the learned configuration and prevents training/evaluation date overlap.

Outputs:

```text
outputs/
├── final-1.json
├── final-2.json
└── final-3.json

logs/
└── improvement_log.json
```

## Testing

```bash
pytest -q
```

## Limitations

Player agents simulate persona-specific news access and solving behavior. They cannot fully reproduce human intuition, cultural knowledge, wordplay interpretation, or flexible solving strategies. Real human playtesting would provide stronger difficulty calibration.

## Author

Your Name  
GitHub: <your-github-link>
