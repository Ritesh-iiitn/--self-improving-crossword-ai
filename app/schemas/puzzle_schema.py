from __future__ import annotations

import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.news_schema import CanonicalTopic, NewsSourceMeta

GRID_SIZE = 9
WORD_COUNT = 8
MIN_ANSWER_LEN = 3


class AttemptEntry(BaseModel):
    word: str = Field(..., min_length=2)
    guess: str = ""

    @field_validator("guess")
    @classmethod
    def uppercase_guess(cls, value: str) -> str:
        return value.strip().upper()


class PersonaPlay(BaseModel):
    persona: Literal["sports_fan", "entertainment_fan", "current_affairs_fan"]
    attempts: list[AttemptEntry] = Field(default_factory=list)
    gave_up: bool
    words_solved: int = Field(..., ge=0, le=WORD_COUNT)


class WordEntry(BaseModel):
    id: str = Field(..., pattern=r"^\d+[AD]$")
    direction: Literal["across", "down"]
    row: int = Field(..., ge=1, le=GRID_SIZE)
    col: int = Field(..., ge=1, le=GRID_SIZE)
    answer: str = Field(..., min_length=MIN_ANSWER_LEN, max_length=GRID_SIZE)
    clue: str = Field(..., min_length=3)
    topic: CanonicalTopic
    source: NewsSourceMeta

    @field_validator("answer")
    @classmethod
    def check_answer_letters(cls, value: str) -> str:
        value = value.strip().upper()
        if not re.fullmatch(r"[A-Z]+", value):
            raise ValueError("Answer must be uppercase A-Z only")
        return value


class PlacedWord(BaseModel):
    id: str
    direction: Literal["across", "down"]
    row: int = Field(..., ge=1, le=GRID_SIZE)
    col: int = Field(..., ge=1, le=GRID_SIZE)
    answer: str = Field(..., min_length=MIN_ANSWER_LEN, max_length=GRID_SIZE)


class CandidateClue(BaseModel):
    text: str = Field(..., min_length=3)
    difficulty: float = Field(default=0.5, ge=0.0, le=1.0)
    style: str = "standard"
    factual_score: float = Field(default=0.0, ge=0.0, le=1.0)
    ambiguity_score: float = Field(default=0.0, ge=0.0, le=1.0)
    leakage_free: bool = True
    readability_score: float = Field(default=0.0, ge=0.0, le=1.0)
    difficulty_alignment: float = Field(default=0.0, ge=0.0, le=1.0)
    news_relevance_score: float = Field(default=0.0, ge=0.0, le=1.0)
    total_score: float = Field(default=0.0, ge=0.0, le=1.0)
    rejection_reason: str = ""


class PuzzleExport(BaseModel):
    puzzle_id: str = Field(..., min_length=1)
    news_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    grid: list[str]
    words: list[WordEntry]
    plays: list[PersonaPlay]

    @field_validator("news_date")
    @classmethod
    def validate_news_date(cls, value: str) -> str:
        date.fromisoformat(value)
        return value

    @field_validator("grid")
    @classmethod
    def validate_grid_shape(cls, value: list[str]) -> list[str]:
        if len(value) != GRID_SIZE:
            raise ValueError(f"Grid must have exactly {GRID_SIZE} rows")
        for row in value:
            if len(row) != GRID_SIZE or not re.fullmatch(r"[A-Z#]+", row):
                raise ValueError("Each grid row must be 9 chars of A-Z or #")
        return value

    @model_validator(mode="after")
    def validate_word_count(self) -> "PuzzleExport":
        if len(self.words) != WORD_COUNT:
            raise ValueError(f"Puzzle must contain exactly {WORD_COUNT} words")
        if len({w.answer for w in self.words}) != WORD_COUNT:
            raise ValueError("All 8 answers must be unique")
        if len({w.id for w in self.words}) != WORD_COUNT:
            raise ValueError("All 8 word IDs must be unique")
        return self
