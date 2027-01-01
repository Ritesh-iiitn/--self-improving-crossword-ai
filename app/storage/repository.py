from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Optional

from app.schemas.player_schema import (
    CreatorConfig,
    OptimizationRecord,
    RoundEvaluationReport,
)
from app.schemas.puzzle_schema import PuzzleExport
from app.storage.database import Database


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class ExperimentRepository:
    """Repository for persisting Creator configs, rounds, optimization logs, and evaluations."""

    def __init__(self, db: Database) -> None:
        self.db = db

    def save_creator_config(
        self,
        config: CreatorConfig,
        source_round: Optional[int] = None,
        notes: str = "",
    ) -> CreatorConfig:
        with self.db.connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO creator_configs (created_at, config_json, source_round, notes)
                VALUES (?, ?, ?, ?)
                """,
                (_utc_now(), config.model_dump_json(), source_round, notes),
            )
            version = int(cursor.lastrowid)
            updated = config.model_copy(update={"version": version})
            conn.execute(
                "UPDATE creator_configs SET config_json = ? WHERE version = ?",
                (updated.model_dump_json(), version),
            )
            return updated

    def get_latest_creator_config(self) -> Optional[CreatorConfig]:
        with self.db.connection() as conn:
            row = conn.execute(
                "SELECT version, config_json FROM creator_configs ORDER BY version DESC LIMIT 1"
            ).fetchone()
        if row is None:
            return None
        config = CreatorConfig.model_validate_json(row["config_json"])
        return config.model_copy(update={"version": int(row["version"])})

    def get_or_create_initial_config(self, default: Optional[CreatorConfig] = None) -> CreatorConfig:
        latest = self.get_latest_creator_config()
        if latest is not None:
            return latest
        return self.save_creator_config(
            default or CreatorConfig(),
            source_round=0,
            notes="Initial default creator configuration",
        )

    def save_training_round(self, report: RoundEvaluationReport, puzzle: PuzzleExport) -> int:
        with self.db.connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO training_rounds (
                    round_number, puzzle_id, news_date, config_version,
                    combined_loss, mean_words_solved, all_in_target_band,
                    evaluation_json, puzzle_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report.round_number,
                    report.puzzle_id,
                    report.news_date,
                    report.config_version,
                    report.combined_loss,
                    report.mean_words_solved,
                    int(report.all_in_target_band),
                    report.model_dump_json(),
                    puzzle.model_dump_json(),
                    _utc_now(),
                ),
            )
            return int(cursor.lastrowid)

    def save_optimization_record(self, record: OptimizationRecord) -> int:
        with self.db.connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO optimization_history (
                    round_number, puzzle_id, news_date,
                    previous_config_version, new_config_version,
                    objective_before, persona_scores_json,
                    identified_problems_json, parameters_changed_json,
                    record_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.round_number,
                    record.puzzle_id,
                    record.news_date,
                    record.previous_config.version,
                    record.new_config.version,
                    record.objective_before,
                    json.dumps(record.persona_scores),
                    json.dumps(record.identified_problems),
                    json.dumps(record.parameters_changed),
                    record.model_dump_json(),
                    _utc_now(),
                ),
            )
            return int(cursor.lastrowid)

    def save_evaluation_run(
        self,
        report: RoundEvaluationReport,
        puzzle: PuzzleExport,
        output_path: str,
    ) -> int:
        with self.db.connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO evaluation_runs (
                    puzzle_id, news_date, config_version,
                    combined_loss, mean_words_solved, all_in_target_band,
                    evaluation_json, puzzle_json, output_path, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report.puzzle_id,
                    report.news_date,
                    report.config_version,
                    report.combined_loss,
                    report.mean_words_solved,
                    int(report.all_in_target_band),
                    report.model_dump_json(),
                    puzzle.model_dump_json(),
                    output_path,
                    _utc_now(),
                ),
            )
            return int(cursor.lastrowid)

    def list_training_rounds(self) -> list[RoundEvaluationReport]:
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT evaluation_json FROM training_rounds ORDER BY round_number ASC, id ASC"
            ).fetchall()
        return [RoundEvaluationReport.model_validate_json(row["evaluation_json"]) for row in rows]

    def list_optimization_history(self) -> list[OptimizationRecord]:
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT record_json FROM optimization_history ORDER BY round_number ASC, id ASC"
            ).fetchall()
        return [OptimizationRecord.model_validate_json(row["record_json"]) for row in rows]

    def list_config_versions(self) -> list[CreatorConfig]:
        with self.db.connection() as conn:
            rows = conn.execute(
                "SELECT version, config_json FROM creator_configs ORDER BY version ASC"
            ).fetchall()
        return [
            CreatorConfig.model_validate_json(row["config_json"]).model_copy(update={"version": int(row["version"])})
            for row in rows
        ]
