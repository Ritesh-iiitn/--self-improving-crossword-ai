from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS creator_configs (
    version INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    config_json TEXT NOT NULL,
    source_round INTEGER,
    notes TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS training_rounds (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    round_number INTEGER NOT NULL,
    puzzle_id TEXT NOT NULL,
    news_date TEXT NOT NULL,
    config_version INTEGER NOT NULL,
    combined_loss REAL NOT NULL,
    mean_words_solved REAL NOT NULL,
    all_in_target_band INTEGER NOT NULL,
    evaluation_json TEXT NOT NULL,
    puzzle_json TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (config_version) REFERENCES creator_configs(version)
);

CREATE TABLE IF NOT EXISTS optimization_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    round_number INTEGER NOT NULL,
    puzzle_id TEXT NOT NULL,
    news_date TEXT NOT NULL,
    previous_config_version INTEGER NOT NULL,
    new_config_version INTEGER NOT NULL,
    objective_before REAL NOT NULL,
    persona_scores_json TEXT NOT NULL,
    identified_problems_json TEXT NOT NULL,
    parameters_changed_json TEXT NOT NULL,
    record_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS evaluation_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    puzzle_id TEXT NOT NULL,
    news_date TEXT NOT NULL,
    config_version INTEGER NOT NULL,
    combined_loss REAL NOT NULL,
    mean_words_solved REAL NOT NULL,
    all_in_target_band INTEGER NOT NULL,
    evaluation_json TEXT NOT NULL,
    puzzle_json TEXT NOT NULL,
    output_path TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


class Database:
    """Thin SQLite database manager with automatic schema initialization."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def initialize(self) -> None:
        with self.connection() as conn:
            conn.executescript(SCHEMA_SQL)

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            # Guard against the DB file being deleted/recreated while a server is running.
            has_schema = conn.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='training_rounds'"
            ).fetchone()
            if has_schema is None:
                conn.executescript(SCHEMA_SQL)
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
