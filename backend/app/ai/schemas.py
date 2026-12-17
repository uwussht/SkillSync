"""The contract between the AI layer, the API (P1), the UI (P3/P4) and sample data (P5).

These Pydantic models are the single source of truth for every JSON shape in SkillSync.
Changing a field here is a team-wide change: announce it.
"""
from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field


class Base(BaseModel):
    model_config = ConfigDict(use_enum_values=False, populate_by_name=True)


# --------------------------------------------------------------------------- enums


class Lang(str, Enum):
    KK = "kk"
    RU = "ru"
    EN = "en"


class Level(str, Enum):
    BEGINNER = "beginner"
    MIDDLE = "middle"
    SENIOR = "senior"


class GapStatus(str, Enum):
    COVERED = "covered"
    TO_ADD = "to_add"
    LEARNED_IN_PRACTICE = "learned_in_practice"
    NOT_FOR_SPECIALTY = "not_for_specialty"


class Coverage(str, Enum):
    COVERED = "covered"
    PARTLY = "partly_covered"
    NOT = "not_covered"


class DiffKind(str, Enum):
    ADDED = "added"
    REMOVED = "removed"
    CHANGED = "changed"


class SourceType(str, Enum):
    VACANCY = "vacancy"
    MENTOR_REVIEW = "mentor_review"
    EMPLOYER_TEST = "employer_test"
    SYLLABUS = "syllabus"


class SuggestionKind(str, Enum):
    ADD_TOPIC = "add_topic"
    ADD_OUTCOME = "add_outcome"
    EDIT_TOPIC = "edit_topic"
    REALLOCATE_HOURS = "reallocate_hours"
    REMOVE_TOPIC = "remove_topic"
    ADD_ASSESSMENT = "add_assessment"


class SuggestionStatus(str, Enum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    EDITED = "edited"
    REJECTED = "rejected"


class ConfidenceLabel(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


# ------------------------------------------------------------------- evidence/quotes


class Quote(Base):
    """A verbatim fragment of a source document.

    `verified` is set by code (verify/quotes.py), never by the model. An unverified quote
    is dropped before it reaches the UI.
    """

    text: str
    lang: Lang | None = None
    source_type: SourceType
    source_id: str
    source_url: str | None = None
    employer: str | None = None
    posted_at: date | None = None
    char_start: int | None = None
    char_end: int | None = None
    verified: bool = False


class Evidence(Base):
    """One link in the "Why?" chain: quote -> skill -> missing outcome -> change."""

    skill: str
    quote: Quote
    note: str | None = None


# ---------------------------------------------------------------------- skills


class SkillMention(Base):
    """A skill as the model found it in one document, before normalization."""

    raw_text: str
    canonical: str | None = None
    lang: Lang | None = None
    level: Level | None = None
    is_tool: bool = False
    is_certificate: bool = False
    quote: Quote | None = None


class CanonicalSkill(Base):
    """A skill after kk/ru/en merging."""

    key: str                      # stable slug, e.g. "plc_diagnostics"
    label: dict[str, str]         # {"kk": ..., "ru": ..., "en": ...}
    aliases: list[str] = Field(default_factory=list)
    category: str | None = None
    prerequisites: list[str] = Field(default_factory=list)


# -------------------------------------------------------------------- vacancies


class Vacancy(Base):
    id: str
    title: str
    employer: str
    employer_key: str | None = None      # normalized, used for unique-employer counts
    region: str | None = None
    posted_at: date | None = None
    source_url: str | None = None
    raw_text: str = ""
    is_sample: bool = False

    # filled by extraction
    skills: list[SkillMention] = Field(default_factory=list)
    tools: list[str] = Field(default_factory=list)
    certificates: list[str] = Field(default_factory=list)
    required_level: Level | None = None
    experience_years: float | None = None
    quotes: list[Quote] = Field(default_factory=list)

    # filled by relevance / dedupe (code, with an LLM reason string)
    relevant: bool = True
    relevance_reason: str = ""
    duplicate_of: str | None = None
    excluded_reason: str | None = None
    inclusivity_flags: list[InclusivityFlag] = Field(default_factory=list)


class MentorReview(Base):
    id: str
    author: str
    role: str | None = None
    employer: str | None = None
    region: str | None = None
    created_at: date | None = None
    text: str
    is_sample: bool = False
    skills: list[SkillMention] = Field(default_factory=list)
    quotes: list[Quote] = Field(default_factory=list)


# --------------------------------------------------------------------- syllabus


class Topic(Base):
    id: str
    title: str
    hours: float = 0
    locked: bool = False          # methodist-locked: never suggest cutting it
    is_new: bool = False          # added by an accepted suggestion


class Outcome(Base):
    id: str
    text: str
    level: Level | None = None
    is_new: bool = False


class Module(Base):
    id: str
    code: str | None = None
    title: str
    hours_total: float = 0
    hours_theory: float = 0
    hours_practice: float = 0
    topics: list[Topic] = Field(default_factory=list)
    outcomes: list[Outcome] = Field(default_factory=list)
    order: int = 0


class Syllabus(Base):
    id: str
    title: str
    specialty: str                 # data, not hardcoded
    region: str                    # data, not hardcoded
    lang: Lang = Lang.RU
    year: int | None = None
    source_format: Literal["docx", "pdf", "text"] = "text"
    source_filename: str | None = None
    modules: list[Module] = Field(default_factory=list)
    is_sample: bool = False
    extraction_confidence: float | None = None
    needs_review: bool = True      # methodist corrects extraction before analysis


# --------------------------------------------------------------- employer tests


class TestTask(Base):
    id: str
    number: int
    text: str
    points: float | None = None
    skill: str | None = None
    skill_key: str | None = None
    level: Level | None = None
    module_id: str | None = None
    quote: Quote | None = None
    coverage: Coverage = Coverage.NOT
    explanation: str = ""
    corrected_by_methodist: bool = False


class EmployerTest(Base):
    id: str
    company: str
    position: str | None = None
    taken_at: date | None = None
    passing_score: float | None = None
    permission_confirmed: bool = False   # methodist confirms at upload; required
    source_format: Literal["docx", "pdf", "text"] = "text"
    raw_text: str = ""
    is_sample: bool = False
    tasks: list[TestTask] = Field(default_factory=list)


class PracticeTask(Base):
    """Newly written task for the same skill+level. Never a copy of the company's task."""

    id: str
    number: int
    text: str
    skill_key: str
    level: Level
    points: float = 1
    expected_answer: str | None = None
    rubric: list[RubricRow] = Field(default_factory=list)


class PracticeTest(Base):
    id: str
    title: str
    lang: Lang = Lang.RU
    based_on_test_id: str | None = None
    tasks: list[PracticeTask] = Field(default_factory=list)
    disclaimer: str = ""


class PracticeResult(Base):
    """Anonymous, aggregated. Shown separately from readiness."""

    skill_key: str
    average_score: float
    students_count: int | None = None


# --------------------------------------------------------------------- scoring


class ConfidenceBreakdown(Base):
    unique_employers_points: float = 0     # max 40, full at >= 5
    recency_points: float = 0              # max 20, full within 90 days
    mentor_points: float = 0               # max 20
    direct_evidence_points: float = 0      # max 20
    total: float = 0
    label: ConfidenceLabel = ConfidenceLabel.LOW
    unique_employers: int = 0
    newest_posting_age_days: int | None = None
    mentor_confirmations: int = 0


class MatchScore(Base):
    covered: int = 0
    in_demand_total: int = 0
    score: float = 0
    projected_score: float | None = None
    in_demand_threshold: int = 3


class TestReadiness(Base):
    points_earned: float = 0
    points_total: float = 0
    score: float = 0
    projected_score: float | None = None
    equal_weight_used: bool = False
    note: str = (
        "Readiness shows how well the syllabus covers the test. "
        "It does not predict student results."
    )


# ------------------------------------------------------------------- gaps/changes


class SkillGap(Base):
    skill_key: str
    label: dict[str, str] = Field(default_factory=dict)
    status: GapStatus = GapStatus.TO_ADD
    unique_employers: int = 0
    vacancy_ids: list[str] = Field(default_factory=list)
    mentor_ids: list[str] = Field(default_factory=list)
    test_task_ids: list[str] = Field(default_factory=list)
    recommended_level: Level | None = None
    levels_requested: dict[str, int] = Field(default_factory=dict)
    covered_by_module_ids: list[str] = Field(default_factory=list)
    evidence: list[Evidence] = Field(default_factory=list)
    confidence: ConfidenceBreakdown = Field(default_factory=ConfidenceBreakdown)
    exclusion_reason: str | None = None   # required when status is not_for_specialty
    in_demand: bool = False               # >= 3 unique employers


class Suggestion(Base):
    """One proposed change. Nothing is applied until the methodist accepts it."""

    id: str
    kind: SuggestionKind
    module_id: str
    skill_key: str | None = None
    title: str
    before: str | None = None
    after: str | None = None
    rationale: str = ""
    hours_delta: float = 0
    level: Level | None = None
    evidence: list[Evidence] = Field(default_factory=list)
    confidence: ConfidenceBreakdown = Field(default_factory=ConfidenceBreakdown)
    status: SuggestionStatus = SuggestionStatus.PENDING
    edited_text: str | None = None
    compensations: list[Compensation] = Field(default_factory=list)
    warnings: list[Warning_] = Field(default_factory=list)
    lang: Lang = Lang.RU


class Compensation(Base):
    """What to shorten when a module's hours grow. Never touches locked topics."""

    module_id: str
    topic_id: str
    topic_title: str
    hours_from: float
    hours_to: float
    reason: str


class Warning_(Base):
    model_config = ConfigDict(populate_by_name=True)
    code: str              # e.g. "hours_overflow", "prerequisite_missing", "overload"
    severity: Literal["info", "warning", "blocker"] = "warning"
    message: str


# ------------------------------------------------------------- levels & lessons


class RubricRow(Base):
    criterion: str
    weight: float = 1
    excellent: str = ""
    good: str = ""
    needs_work: str = ""


class Adaptation(Base):
    need: Literal["visual", "hearing", "mobility", "learning"]
    description: str
    same_outcome: bool = True


class LessonStep(Base):
    order: int
    title: str
    hours: float = 0
    kind: Literal["theory", "practice", "assessment"] = "theory"


class LessonPlan(Base):
    skill_key: str
    level: Level
    lang: Lang = Lang.RU
    outcome: str
    steps: list[LessonStep] = Field(default_factory=list)
    hours_theory: float = 0
    hours_practice: float = 0
    assessment_task: str = ""
    rubric: list[RubricRow] = Field(default_factory=list)
    prerequisites: list[str] = Field(default_factory=list)
    adaptations: list[Adaptation] = Field(default_factory=list)
    warnings: list[Warning_] = Field(default_factory=list)
    is_elective: bool = False      # senior is normally advanced/elective
    recommended: bool = False      # AI recommends one of the three


# ------------------------------------------------------------------- inclusivity


class InclusivityFlag(Base):
    """A vacancy requirement that may exclude people unnecessarily. Human review only."""

    quote: Quote
    category: Literal[
        "age", "gender", "physical", "citizenship", "appearance", "other"
    ] = "other"
    explanation: str = ""
    reviewed: bool = False


# --------------------------------------------------------------------- teachers


class Teacher(Base):
    id: str
    full_name: str
    skills: list[str] = Field(default_factory=list)        # canonical skill keys
    skill_levels: dict[str, Level] = Field(default_factory=dict)
    languages: list[Lang] = Field(default_factory=list)
    max_hours: float = 0
    assigned_hours: float = 0
    is_sample: bool = False

    @property
    def free_hours(self) -> float:
        return self.max_hours - self.assigned_hours


class TeacherRecommendation(Base):
    teacher_id: str
    full_name: str
    score: float                       # 0-100, computed in code
    reasons: list[str] = Field(default_factory=list)
    warnings: list[Warning_] = Field(default_factory=list)
    skill_fit: float = 0
    level_fit: float = 0
    language_fit: float = 0
    hours_fit: float = 0


class TeacherRecommendationSet(Base):
    module_id: str
    required_skills: list[str] = Field(default_factory=list)
    required_hours: float = 0
    lang: Lang = Lang.RU
    recommendations: list[TeacherRecommendation] = Field(default_factory=list)
    training_needed: bool = False
    training_note: str = ""


# ------------------------------------------------------------------------- diff


class DiffEntry(Base):
    """One difference between two syllabus versions.

    `kind` drives the colour, `label` is the text that must appear beside it: colour
    alone never carries meaning.
    """

    kind: DiffKind
    target: Literal["module", "topic", "outcome", "hours"]
    module_id: str | None = None
    module_title: str | None = None
    item_id: str | None = None
    title: str = ""
    before: str | None = None
    after: str | None = None
    label: str = ""
    hours_delta: float = 0
    locked: bool = False


class SyllabusDiff(Base):
    from_label: str = ""
    to_label: str = ""
    entries: list[DiffEntry] = Field(default_factory=list)
    hours_before: float = 0
    hours_after: float = 0
    counts: dict[str, int] = Field(default_factory=dict)

    @property
    def is_empty(self) -> bool:
        return not self.entries


# ---------------------------------------------------------------------- versions


class SyllabusVersion(Base):
    id: str
    syllabus_id: str
    number: int
    created_at: datetime
    author: str
    summary: str = ""
    applied_suggestion_ids: list[str] = Field(default_factory=list)
    snapshot: Syllabus | None = None
    match_score: MatchScore | None = None
    reasons: list[str] = Field(default_factory=list)
    restored_from: str | None = None
    hours_total: float = 0


# --------------------------------------------------------------------- AI result


class AIMeta(Base):
    model: str = ""
    demo_mode: bool = False
    cache_hit: bool = False
    cache_key: str | None = None
    latency_ms: int | None = None
    repaired: bool = False
    error: str | None = None


class AIResult(Base):
    """Uniform envelope so the UI always has a loading/empty/error story."""

    ok: bool = True
    meta: AIMeta = Field(default_factory=AIMeta)
    data: Any = None
    dropped_quotes: int = 0
    warnings: list[Warning_] = Field(default_factory=list)


Vacancy.model_rebuild()
Suggestion.model_rebuild()
PracticeTask.model_rebuild()
