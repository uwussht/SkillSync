# -*- coding: utf-8 -*-
"""Pydantic schemas every LLM answer must match. No scores here - the app
computes all numbers itself."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

Level = Literal["Beginner", "Middle", "Senior"]


# --- vacancy / test extraction -------------------------------------------- #
class ExtractedSkill(BaseModel):
    name: str
    level: Level | None = None
    quote: str | None = None


class ExtractedVacancy(BaseModel):
    title: str = ""
    employer: str = ""
    region: str | None = None
    date_posted: str | None = None
    experience: str | None = None
    required_level: Level | None = None
    tools: list[str] = Field(default_factory=list)
    certificates: list[str] = Field(default_factory=list)
    source_url: str | None = None
    skills: list[ExtractedSkill] = Field(default_factory=list)
    relevant: bool = True
    relevance_reason: str = ""


class ExtractedVacancies(BaseModel):
    vacancies: list[ExtractedVacancy] = Field(default_factory=list)


# --- syllabus extraction --------------------------------------------------- #
class ExtractedTopic(BaseModel):
    title: str
    hours: int = 0


class ExtractedOutcome(BaseModel):
    text: str
    level: Level | None = None


class ExtractedModule(BaseModel):
    code: str | None = None
    title: str
    theory_hours: int = 0
    practice_hours: int = 0
    topics: list[ExtractedTopic] = Field(default_factory=list)
    outcomes: list[ExtractedOutcome] = Field(default_factory=list)
    source_quote: str | None = None


class ExtractedSyllabus(BaseModel):
    title: str = ""
    language: str = "ru"
    modules: list[ExtractedModule] = Field(default_factory=list)
    # What the document states about itself, kept apart from what was parsed out
    # of it, so the two can be compared at the review step instead of merged.
    declared_total_hours: int = 0
    declared_theory_hours: int = 0
    declared_practice_hours: int = 0
    warnings: list[str] = Field(default_factory=list)


# --- lesson plans ---------------------------------------------------------- #
class Adaptation(BaseModel):
    need: Literal["visual", "hearing", "mobility", "learning"]
    adaptation: str
    same_outcome: bool = True


class RubricRow(BaseModel):
    criterion: str
    levels: dict[str, str] = Field(default_factory=dict)


class LevelPlan(BaseModel):
    level: Level
    learning_outcome: str
    lesson_plan: list[str] = Field(default_factory=list)
    theory_hours: int = 0
    practice_hours: int = 0
    assessment_task: str = ""
    rubric: list[RubricRow] = Field(default_factory=list)
    prerequisite_skills: list[str] = Field(default_factory=list)
    adaptations: list[Adaptation] = Field(default_factory=list)


class SkillPlan(BaseModel):
    skill: str
    recommended_level: Level = "Middle"
    rationale: str = ""
    suggested_topic_title: str = ""
    suggested_module_code: str | None = None
    levels: list[LevelPlan] = Field(default_factory=list)


# --- practice test --------------------------------------------------------- #
class PracticeTaskOut(BaseModel):
    text: str
    skill: str
    level: Level = "Middle"
    points: float = 1.0
    rubric: str | None = None


class PracticeTestOut(BaseModel):
    title: str = "Тренировочный тест"
    tasks: list[PracticeTaskOut] = Field(default_factory=list)


# --- employer test analysis ------------------------------------------------ #
class AnalyzedTask(BaseModel):
    number: int
    skill: str
    level: Level = "Middle"
    module_code: str | None = None
    quote: str | None = None
    status: Literal["covered", "partly", "not_covered"] = "not_covered"
    explanation: str = ""
    points: float | None = None


class AnalyzedTest(BaseModel):
    company: str = ""
    position: str | None = None
    date: str | None = None
    passing_score: float | None = None
    tasks: list[AnalyzedTask] = Field(default_factory=list)


# --- skill splitting (stability score) ------------------------------------- #
SkillType = Literal["general", "mixed", "product_specific", "company_internal"]


class SkillSplit(BaseModel):
    """One skill split into the part that lasts and the part that changes.

    "Siemens TIA Portal V18" -> stable "PLC programming",
    changing "TIA Portal V18". No points here: the app scores it.
    """
    stable_part: str = ""
    changing_part: str | None = None
    skill_type: SkillType = "mixed"
    reason: str = ""
    quote: str = ""
