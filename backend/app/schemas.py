# -*- coding: utf-8 -*-
"""Request/response schemas for the API."""
from __future__ import annotations

import datetime as dt
from typing import Any, Literal

from pydantic import BaseModel, Field

Level = Literal["Beginner", "Middle", "Senior"]
GapStatus = Literal["covered", "to_add", "learned_in_practice", "not_for_specialty"]
TaskStatus = Literal["covered", "partly", "not_covered"]
Lang = Literal["kk", "ru", "en"]


class Ok(BaseModel):
    ok: bool = True
    detail: str | None = None


# --- syllabus -------------------------------------------------------------- #
class TopicIn(BaseModel):
    id: int | None = None
    title: str
    hours: int = 0
    locked: bool = False
    skill_key: str | None = None


class OutcomeIn(BaseModel):
    id: int | None = None
    text: str
    level: Level | None = None
    locked: bool = False


class ModuleIn(BaseModel):
    id: int | None = None
    code: str | None = None
    title: str
    theory_hours: int = 0
    practice_hours: int = 0
    locked: bool = False
    topics: list[TopicIn] = Field(default_factory=list)
    outcomes: list[OutcomeIn] = Field(default_factory=list)


class SyllabusConfirm(BaseModel):
    """What the methodist confirms after correcting the extraction."""
    title: str | None = None
    language: Lang | None = None
    region_id: int | None = None
    specialty_id: int | None = None
    modules: list[ModuleIn]


class SyllabusOut(BaseModel):
    id: int
    title: str
    language: str
    source_type: str
    source_filename: str | None
    extraction_confirmed: bool
    is_sample: bool
    region: dict | None = None
    specialty: dict | None = None
    modules: list[dict] = Field(default_factory=list)
    created_at: dt.datetime


class LockIn(BaseModel):
    locked: bool = True


# --- vacancies -------------------------------------------------------------- #
class VacancyImportIn(BaseModel):
    format: Literal["json", "csv", "text"]
    content: str
    replace_samples: bool = False
    region_name: str | None = None


class VacancyRelevanceIn(BaseModel):
    relevant: bool
    reason: str = ""


# --- mentor reviews --------------------------------------------------------- #
class MentorReviewIn(BaseModel):
    mentor_name: str
    employer: str | None = None
    region: str | None = None
    date: dt.date | None = None
    text: str
    language: Lang = "ru"
    skills: list[str] = Field(default_factory=list)


# --- gaps / proposals ------------------------------------------------------- #
class GapStatusIn(BaseModel):
    status: GapStatus
    reason: str = ""


class GapLevelIn(BaseModel):
    level: Level


class ProposalEditIn(BaseModel):
    topic_title: str | None = None
    hours: int | None = None
    theory_hours: int | None = None
    practice_hours: int | None = None
    learning_outcome: str | None = None
    lesson_plan: list[str] | None = None
    assessment_task: str | None = None
    module_id: int | None = None
    level: Level | None = None
    approved_reductions: list[dict] | None = None


class ProposalDecisionIn(BaseModel):
    status: Literal["accepted", "rejected", "pending"]
    note: str = ""


class ApproveIn(BaseModel):
    author: str = "methodist"
    reason: str = ""


# --- teachers --------------------------------------------------------------- #
class TeacherIn(BaseModel):
    name: str
    skills: list[str] = Field(default_factory=list)
    skill_level: Level = "Middle"
    languages: list[Lang] = Field(default_factory=list)
    max_hours: int = 0
    assigned_hours: int = 0
    note: str | None = None


class AssignIn(BaseModel):
    teacher_id: int
    hours: int


# --- employer tests ---------------------------------------------------------- #
class TestUploadIn(BaseModel):
    company: str
    position: str | None = None
    date: dt.date | None = None
    passing_score: float | None = None
    permission_confirmed: bool = False
    permission_note: str | None = None
    content: str
    language: Lang = "ru"


class TaskStatusIn(BaseModel):
    status: TaskStatus
    explanation: str = ""


class PracticeResultIn(BaseModel):
    practice_test_id: int | None = None
    results: list[dict[str, Any]]


# --- versions ----------------------------------------------------------------- #
class RestoreIn(BaseModel):
    author: str = "methodist"


# --- stability score ---------------------------------------------------------- #
FutureNeed = Literal["yes", "no", "not_sure"]
# "unclear" is one of the four the specification's table names ("a new skill seen
# in one vacancy"), and the score already reads it: generality 0, straight to the
# watch list. The methodist can therefore set it, not only live with it.
SkillTypeIn = Literal["general", "mixed", "product_specific", "company_internal",
                      "unclear"]
RecommendationIn = Literal["company_training", "watch_list", "short_course", "syllabus"]


class CompanyRequestIn(BaseModel):
    company: str
    position: str | None = None
    region: str | None = None
    date: dt.date | None = None
    text: str = ""
    language: Lang = "ru"
    future_need: FutureNeed = "not_sure"
    relevant: bool = True


class ClassificationIn(BaseModel):
    """The methodist's correction of a split. The score is recalculated after."""
    stable_part: str
    changing_part: str | None = None
    skill_type: SkillTypeIn
    reason: str | None = None


class StabilityDecisionIn(BaseModel):
    decision: RecommendationIn
    reason: str | None = None
