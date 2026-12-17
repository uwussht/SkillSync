"""SQLAlchemy models.

Design notes:
* Region and Specialty are rows, never constants - the Atyrau / Industrial
  Automation demo is just the seeded data.
* Everything a methodist can override has an explicit *_override column so the
  AI suggestion and the human decision stay distinguishable.
"""
from __future__ import annotations

import datetime as dt
from typing import Any

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


# --------------------------------------------------------------------------- #
# Catalog
# --------------------------------------------------------------------------- #
class Region(Base):
    __tablename__ = "regions"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True)
    name_en: Mapped[str] = mapped_column(String(128))
    name_ru: Mapped[str] = mapped_column(String(128))
    name_kk: Mapped[str] = mapped_column(String(128))
    is_sample: Mapped[bool] = mapped_column(Boolean, default=True)


class Specialty(Base):
    __tablename__ = "specialties"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True)
    name_en: Mapped[str] = mapped_column(String(256))
    name_ru: Mapped[str] = mapped_column(String(256))
    name_kk: Mapped[str] = mapped_column(String(256))
    is_sample: Mapped[bool] = mapped_column(Boolean, default=True)


class Skill(Base):
    """Canonical skill + every wording seen in kk / ru / en."""
    __tablename__ = "skills"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(128), unique=True)       # stable slug
    name_en: Mapped[str] = mapped_column(String(256))
    name_ru: Mapped[str] = mapped_column(String(256))
    name_kk: Mapped[str] = mapped_column(String(256))
    aliases: Mapped[list[str]] = mapped_column(JSON, default=list)   # raw wordings
    category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    is_sample: Mapped[bool] = mapped_column(Boolean, default=True)

    def localized(self, lang: str) -> str:
        return {"en": self.name_en, "ru": self.name_ru, "kk": self.name_kk}.get(lang, self.name_en)


# --------------------------------------------------------------------------- #
# Syllabus
# --------------------------------------------------------------------------- #
class Syllabus(Base):
    __tablename__ = "syllabi"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(512))
    region_id: Mapped[int | None] = mapped_column(ForeignKey("regions.id"), nullable=True)
    specialty_id: Mapped[int | None] = mapped_column(ForeignKey("specialties.id"), nullable=True)
    source_type: Mapped[str] = mapped_column(String(16), default="text")   # docx | pdf | text
    source_filename: Mapped[str | None] = mapped_column(String(512), nullable=True)
    stored_path: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    raw_text: Mapped[str] = mapped_column(Text, default="")
    language: Mapped[str] = mapped_column(String(8), default="ru")
    extraction_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    is_sample: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=_now)

    region: Mapped[Region | None] = relationship()
    specialty: Mapped[Specialty | None] = relationship()
    modules: Mapped[list["Module"]] = relationship(
        back_populates="syllabus", cascade="all, delete-orphan", order_by="Module.position"
    )


class Module(Base):
    __tablename__ = "modules"
    id: Mapped[int] = mapped_column(primary_key=True)
    syllabus_id: Mapped[int] = mapped_column(ForeignKey("syllabi.id", ondelete="CASCADE"))
    code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    title: Mapped[str] = mapped_column(String(512))
    position: Mapped[int] = mapped_column(Integer, default=0)
    theory_hours: Mapped[int] = mapped_column(Integer, default=0)
    practice_hours: Mapped[int] = mapped_column(Integer, default=0)
    locked: Mapped[bool] = mapped_column(Boolean, default=False)   # methodist lock
    source_quote: Mapped[str | None] = mapped_column(Text, nullable=True)

    syllabus: Mapped[Syllabus] = relationship(back_populates="modules")
    topics: Mapped[list["Topic"]] = relationship(
        back_populates="module", cascade="all, delete-orphan", order_by="Topic.position"
    )
    outcomes: Mapped[list["LearningOutcome"]] = relationship(
        back_populates="module", cascade="all, delete-orphan", order_by="LearningOutcome.position"
    )
    assignments: Mapped[list["Assignment"]] = relationship(
        back_populates="module", cascade="all, delete-orphan"
    )

    @property
    def total_hours(self) -> int:
        return (self.theory_hours or 0) + (self.practice_hours or 0)


class Topic(Base):
    __tablename__ = "topics"
    id: Mapped[int] = mapped_column(primary_key=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(512))
    hours: Mapped[int] = mapped_column(Integer, default=0)
    position: Mapped[int] = mapped_column(Integer, default=0)
    locked: Mapped[bool] = mapped_column(Boolean, default=False)
    skill_key: Mapped[str | None] = mapped_column(String(128), nullable=True)

    module: Mapped[Module] = relationship(back_populates="topics")


class LearningOutcome(Base):
    __tablename__ = "learning_outcomes"
    id: Mapped[int] = mapped_column(primary_key=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id", ondelete="CASCADE"))
    text: Mapped[str] = mapped_column(Text)
    level: Mapped[str | None] = mapped_column(String(16), nullable=True)  # Beginner|Middle|Senior
    position: Mapped[int] = mapped_column(Integer, default=0)
    locked: Mapped[bool] = mapped_column(Boolean, default=False)

    module: Mapped[Module] = relationship(back_populates="outcomes")


# --------------------------------------------------------------------------- #
# Evidence: vacancies + mentor reviews
# --------------------------------------------------------------------------- #
class ImportBatch(Base):
    __tablename__ = "import_batches"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(32))            # vacancies | mentors | test
    source: Mapped[str] = mapped_column(String(64))          # json | csv | text | sample
    filename: Mapped[str | None] = mapped_column(String(512), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=_now)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)


class Vacancy(Base):
    __tablename__ = "vacancies"
    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("import_batches.id"), nullable=True)
    external_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    title: Mapped[str] = mapped_column(String(512))
    employer: Mapped[str] = mapped_column(String(256))
    employer_key: Mapped[str] = mapped_column(String(256), index=True)   # normalized
    region: Mapped[str | None] = mapped_column(String(128), nullable=True)
    date_posted: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    experience: Mapped[str | None] = mapped_column(String(128), nullable=True)
    required_level: Mapped[str | None] = mapped_column(String(16), nullable=True)
    tools: Mapped[list[str]] = mapped_column(JSON, default=list)
    certificates: Mapped[list[str]] = mapped_column(JSON, default=list)
    source_url: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    raw_text: Mapped[str] = mapped_column(Text, default="")
    language: Mapped[str] = mapped_column(String(8), default="ru")

    relevant: Mapped[bool] = mapped_column(Boolean, default=True)
    relevance_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    relevance_override: Mapped[bool] = mapped_column(Boolean, default=False)

    duplicate_of_id: Mapped[int | None] = mapped_column(ForeignKey("vacancies.id"), nullable=True)
    duplicate_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    inclusivity_flags: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    is_sample: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=_now)

    skills: Mapped[list["VacancySkill"]] = relationship(
        back_populates="vacancy", cascade="all, delete-orphan"
    )

    @property
    def counts_towards_demand(self) -> bool:
        return self.relevant and self.duplicate_of_id is None


class VacancySkill(Base):
    __tablename__ = "vacancy_skills"
    id: Mapped[int] = mapped_column(primary_key=True)
    vacancy_id: Mapped[int] = mapped_column(ForeignKey("vacancies.id", ondelete="CASCADE"))
    skill_id: Mapped[int | None] = mapped_column(ForeignKey("skills.id"), nullable=True)
    raw_name: Mapped[str] = mapped_column(String(256))
    level: Mapped[str | None] = mapped_column(String(16), nullable=True)
    quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    quote_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    quote_language: Mapped[str | None] = mapped_column(String(8), nullable=True)

    vacancy: Mapped[Vacancy] = relationship(back_populates="skills")
    skill: Mapped[Skill | None] = relationship()


class MentorReview(Base):
    __tablename__ = "mentor_reviews"
    id: Mapped[int] = mapped_column(primary_key=True)
    mentor_name: Mapped[str] = mapped_column(String(256))
    employer: Mapped[str | None] = mapped_column(String(256), nullable=True)
    region: Mapped[str | None] = mapped_column(String(128), nullable=True)
    date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    text: Mapped[str] = mapped_column(Text)
    language: Mapped[str] = mapped_column(String(8), default="ru")
    is_sample: Mapped[bool] = mapped_column(Boolean, default=False)

    skills: Mapped[list["MentorReviewSkill"]] = relationship(
        back_populates="review", cascade="all, delete-orphan"
    )


class MentorReviewSkill(Base):
    __tablename__ = "mentor_review_skills"
    id: Mapped[int] = mapped_column(primary_key=True)
    review_id: Mapped[int] = mapped_column(ForeignKey("mentor_reviews.id", ondelete="CASCADE"))
    skill_id: Mapped[int | None] = mapped_column(ForeignKey("skills.id"), nullable=True)
    raw_name: Mapped[str] = mapped_column(String(256))
    quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    quote_verified: Mapped[bool] = mapped_column(Boolean, default=False)

    review: Mapped[MentorReview] = relationship(back_populates="skills")
    skill: Mapped[Skill | None] = relationship()


# --------------------------------------------------------------------------- #
# Employer tests
# --------------------------------------------------------------------------- #
class EmployerTest(Base):
    __tablename__ = "employer_tests"
    id: Mapped[int] = mapped_column(primary_key=True)
    company: Mapped[str] = mapped_column(String(256))
    position: Mapped[str | None] = mapped_column(String(256), nullable=True)
    date: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    passing_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    permission_confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    permission_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_type: Mapped[str] = mapped_column(String(16), default="text")
    source_filename: Mapped[str | None] = mapped_column(String(512), nullable=True)
    raw_text: Mapped[str] = mapped_column(Text, default="")
    language: Mapped[str] = mapped_column(String(8), default="ru")
    is_sample: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=_now)

    tasks: Mapped[list["TestTask"]] = relationship(
        back_populates="test", cascade="all, delete-orphan", order_by="TestTask.number"
    )


class TestTask(Base):
    __tablename__ = "test_tasks"
    id: Mapped[int] = mapped_column(primary_key=True)
    test_id: Mapped[int] = mapped_column(ForeignKey("employer_tests.id", ondelete="CASCADE"))
    number: Mapped[int] = mapped_column(Integer, default=0)
    text: Mapped[str] = mapped_column(Text)
    points: Mapped[float | None] = mapped_column(Float, nullable=True)
    skill_id: Mapped[int | None] = mapped_column(ForeignKey("skills.id"), nullable=True)
    raw_skill: Mapped[str | None] = mapped_column(String(256), nullable=True)
    level: Mapped[str | None] = mapped_column(String(16), nullable=True)
    module_id: Mapped[int | None] = mapped_column(ForeignKey("modules.id"), nullable=True)
    quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    quote_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    status: Mapped[str] = mapped_column(String(16), default="not_covered")  # covered|partly|not_covered
    status_overridden: Mapped[bool] = mapped_column(Boolean, default=False)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)

    test: Mapped[EmployerTest] = relationship(back_populates="tasks")
    skill: Mapped[Skill | None] = relationship()


class PracticeTest(Base):
    __tablename__ = "practice_tests"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_test_id: Mapped[int | None] = mapped_column(ForeignKey("employer_tests.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(512))
    language: Mapped[str] = mapped_column(String(8), default="ru")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=_now)
    tasks: Mapped[list["PracticeTask"]] = relationship(
        back_populates="practice_test", cascade="all, delete-orphan", order_by="PracticeTask.number"
    )


class PracticeTask(Base):
    __tablename__ = "practice_tasks"
    id: Mapped[int] = mapped_column(primary_key=True)
    practice_test_id: Mapped[int] = mapped_column(
        ForeignKey("practice_tests.id", ondelete="CASCADE")
    )
    number: Mapped[int] = mapped_column(Integer, default=0)
    text: Mapped[str] = mapped_column(Text)
    skill_id: Mapped[int | None] = mapped_column(ForeignKey("skills.id"), nullable=True)
    level: Mapped[str | None] = mapped_column(String(16), nullable=True)
    points: Mapped[float] = mapped_column(Float, default=1.0)
    rubric: Mapped[str | None] = mapped_column(Text, nullable=True)

    practice_test: Mapped[PracticeTest] = relationship(back_populates="tasks")
    skill: Mapped[Skill | None] = relationship()


class PracticeResult(Base):
    """Anonymous, aggregated: average score per skill. Never per student."""
    __tablename__ = "practice_results"
    id: Mapped[int] = mapped_column(primary_key=True)
    practice_test_id: Mapped[int | None] = mapped_column(ForeignKey("practice_tests.id"), nullable=True)
    skill_id: Mapped[int | None] = mapped_column(ForeignKey("skills.id"), nullable=True)
    raw_skill: Mapped[str | None] = mapped_column(String(256), nullable=True)
    average_score: Mapped[float] = mapped_column(Float, default=0.0)   # 0..100
    students_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    recorded_at: Mapped[dt.datetime] = mapped_column(DateTime, default=_now)
    skill: Mapped[Skill | None] = relationship()


# --------------------------------------------------------------------------- #
# Analysis output
# --------------------------------------------------------------------------- #
class SkillGap(Base):
    __tablename__ = "skill_gaps"
    __table_args__ = (UniqueConstraint("syllabus_id", "skill_id", name="uq_gap"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    syllabus_id: Mapped[int] = mapped_column(ForeignKey("syllabi.id", ondelete="CASCADE"))
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id"))
    status: Mapped[str] = mapped_column(String(32), default="to_add")
    # covered | to_add | learned_in_practice | not_for_specialty
    status_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    status_overridden: Mapped[bool] = mapped_column(Boolean, default=False)
    recommended_level: Mapped[str | None] = mapped_column(String(16), nullable=True)
    chosen_level: Mapped[str | None] = mapped_column(String(16), nullable=True)
    module_id: Mapped[int | None] = mapped_column(ForeignKey("modules.id"), nullable=True)
    analysis: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # level plans etc.
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=_now)

    skill: Mapped[Skill] = relationship()


class ChangeProposal(Base):
    __tablename__ = "change_proposals"
    id: Mapped[int] = mapped_column(primary_key=True)
    syllabus_id: Mapped[int] = mapped_column(ForeignKey("syllabi.id", ondelete="CASCADE"))
    gap_id: Mapped[int | None] = mapped_column(ForeignKey("skill_gaps.id"), nullable=True)
    origin: Mapped[str] = mapped_column(String(32), default="vacancies")  # vacancies|test|mentor|hours
    kind: Mapped[str] = mapped_column(String(32))
    # add_topic | edit_topic | remove_topic | add_outcome | change_hours | add_module
    module_id: Mapped[int | None] = mapped_column(ForeignKey("modules.id"), nullable=True)
    topic_id: Mapped[int | None] = mapped_column(ForeignKey("topics.id"), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    original_payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    title: Mapped[str] = mapped_column(String(512), default="")
    rationale: Mapped[str] = mapped_column(Text, default="")
    evidence: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)  # "Why?" payload
    level: Mapped[str | None] = mapped_column(String(16), nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="pending")   # pending|accepted|rejected
    edited: Mapped[bool] = mapped_column(Boolean, default=False)
    decided_by: Mapped[str | None] = mapped_column(String(256), nullable=True)
    decided_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)
    applied_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("syllabus_versions.id"), nullable=True
    )
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=_now)


class SyllabusVersion(Base):
    __tablename__ = "syllabus_versions"
    id: Mapped[int] = mapped_column(primary_key=True)
    syllabus_id: Mapped[int] = mapped_column(ForeignKey("syllabi.id", ondelete="CASCADE"))
    number: Mapped[int] = mapped_column(Integer, default=1)
    author: Mapped[str] = mapped_column(String(256), default="methodist")
    summary: Mapped[str] = mapped_column(Text, default="")
    reason: Mapped[str] = mapped_column(Text, default="")
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    changes: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    match_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=_now)


# --------------------------------------------------------------------------- #
# Teachers
# --------------------------------------------------------------------------- #
class Teacher(Base):
    __tablename__ = "teachers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(256))
    skills: Mapped[list[str]] = mapped_column(JSON, default=list)       # skill keys
    skill_level: Mapped[str] = mapped_column(String(16), default="Middle")
    languages: Mapped[list[str]] = mapped_column(JSON, default=list)    # kk|ru|en
    max_hours: Mapped[int] = mapped_column(Integer, default=0)
    assigned_hours: Mapped[int] = mapped_column(Integer, default=0)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_sample: Mapped[bool] = mapped_column(Boolean, default=False)


class Assignment(Base):
    __tablename__ = "assignments"
    id: Mapped[int] = mapped_column(primary_key=True)
    module_id: Mapped[int] = mapped_column(ForeignKey("modules.id", ondelete="CASCADE"))
    teacher_id: Mapped[int] = mapped_column(ForeignKey("teachers.id", ondelete="CASCADE"))
    hours: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=_now)

    module: Mapped[Module] = relationship(back_populates="assignments")
    teacher: Mapped[Teacher] = relationship()
