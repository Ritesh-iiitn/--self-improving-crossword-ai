from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _parse_dates(raw: str, default: list[str]) -> list[str]:
    values = [item.strip() for item in raw.split(",") if item.strip()]
    return values if values else list(default)


@dataclass(frozen=True)
class AppSettings:
    """Application settings loaded from environment variables."""

    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", "").strip())
    gemini_model: str = field(default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip())
    groq_api_key: str = field(default_factory=lambda: os.getenv("GROQ_API_KEY", "").strip())
    groq_model: str = field(default_factory=lambda: os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip())
    llm_provider: str = field(default_factory=lambda: os.getenv("LLM_PROVIDER", "gemini").strip().lower())
    llm_temperature: float = field(default_factory=lambda: float(os.getenv("LLM_TEMPERATURE", "0.4")))
    llm_timeout_seconds: int = field(default_factory=lambda: int(os.getenv("LLM_TIMEOUT_SECONDS", "45")))
    llm_max_retries: int = field(default_factory=lambda: int(os.getenv("LLM_MAX_RETRIES", "3")))

    news_timeout_seconds: int = field(default_factory=lambda: int(os.getenv("NEWS_TIMEOUT_SECONDS", "20")))
    news_max_articles_per_date: int = field(
        default_factory=lambda: int(os.getenv("NEWS_MAX_ARTICLES_PER_DATE", "60"))
    )
    news_cache_dir: Path = field(default_factory=lambda: Path(os.getenv("NEWS_CACHE_DIR", "data/news_cache")))
    gdelt_base_url: str = field(
        default_factory=lambda: os.getenv("GDELT_BASE_URL", "https://api.gdeltproject.org/api/v2/doc/doc").strip()
    )

    database_path: Path = field(default_factory=lambda: Path(os.getenv("DATABASE_PATH", "data/newscrossword.db")))
    output_dir: Path = field(default_factory=lambda: Path(os.getenv("OUTPUT_DIR", "outputs")))
    log_dir: Path = field(default_factory=lambda: Path(os.getenv("LOG_DIR", "logs")))
    log_level: str = field(default_factory=lambda: os.getenv("LOG_LEVEL", "INFO").upper())

    random_seed: int = field(default_factory=lambda: int(os.getenv("RANDOM_SEED", "42")))
    crossword_max_candidate_grids: int = field(
        default_factory=lambda: int(os.getenv("CROSSWORD_MAX_CANDIDATE_GRIDS", "12"))
    )
    crossword_max_backtrack_steps: int = field(
        default_factory=lambda: int(os.getenv("CROSSWORD_MAX_BACKTRACK_STEPS", "50000"))
    )
    crossword_timeout_seconds: float = field(
        default_factory=lambda: float(os.getenv("CROSSWORD_TIMEOUT_SECONDS", "15"))
    )

    training_dates: list[str] = field(
        default_factory=lambda: _parse_dates(
            os.getenv("TRAINING_DATES", ""),
            ["2026-12-20", "2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24"],
        )
    )
    evaluation_dates: list[str] = field(
        default_factory=lambda: _parse_dates(
            os.getenv("EVALUATION_DATES", ""),
            ["2026-12-27", "2026-12-29", "2026-12-31"],
        )
    )

    def ensure_directories(self) -> None:
        self.news_cache_dir.mkdir(parents=True, exist_ok=True)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.log_dir.mkdir(parents=True, exist_ok=True)

    @property
    def has_gemini_key(self) -> bool:
        return bool(self.gemini_api_key and self.gemini_api_key != "your_gemini_api_key_here")

    @property
    def has_groq_key(self) -> bool:
        return bool(self.groq_api_key and self.groq_api_key != "your_groq_api_key_here")


def get_settings() -> AppSettings:
    settings = AppSettings()
    settings.ensure_directories()
    return settings
