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
    COMPANY_REQUEST = "company_request"


class SkillKind(str, Enum):
    """Is this a skill, one vendor's tooling, or one company's own way of working?

    GENERAL covers vendor-neutral knowledge and public standards: PID control,
    IEC 61131-3, Modbus. MIXED is a lasting skill asked for through a particular
    product - "PLC programming in TIA Portal V18" - so part of it survives the
    product. PRODUCT_SPECIFIC is the product and nothing else. COMPANY_INTERNAL
    is one employer's internal procedure, which belongs in that company's own
    training and not in a public programme at all. UNCLEAR is the honest answer
    for a skill seen once, or one the dictionary does not know: there is not
    enough evidence to call it anything yet, so it goes on the watch list rather
    than being guessed into the programme.

    The type decides where the skill goes, and it is the one thing here the
    methodist may correct by hand; the score is then recalculated from it.
    `version` on a split says whether the product is pinned to a release.
    """

    GENERAL = "general"
    MIXED = "mixed"
    PRODUCT_SPECIFIC = "product_specific"
    COMPANY_INTERNAL = "company_internal"
    UNCLEAR = "unclear"


class Route(str, Enum):
    """Where a demanded skill should go. Decided in code, approved by people."""

    SYLLABUS = "syllabus"                  # stable enough for the programme itself
    COURSE = "course"                      # real demand, but it will change
    WATCH_LIST = "watch_list"              # not enough demand yet; keep watching
    COMPANY_TRAINING = "company_training"  # one company's own procedure, not ours

    # The API and the screens call a short course "short_course"; the AI layer
    # calls the same thing COURSE. `api_value` is the one spelling both use.
    @property
    def api_value(self) -> str:
        return "short_course" if self is Route.COURSE else self.value

    @classmethod
    def from_api(cls, value: str) -> "Route":
        return cls.COURSE if value == "short_course" else cls(value)


class StabilityLabel(str, Enum):
    STABLE = "stable"
    SHIFTING = "shifting"
    VOLATILE = "volatile"


class FutureNeed(str, Enum):
    """A company's answer to "will you still need this in 2-3 years?".

    Only YES feeds the future-need signal of the stability score. NOT_SURE is the
    default, and it is worth nothing: silence is not a promise.
    """

    YES = "yes"
    NO = "no"
    NOT_SURE = "not_sure"


class RequestStatus(str, Enum):
    """A company's request as it moves towards joint approval."""

    NEW = "new"
    IN_REVIEW = "in_review"
    ACCEPTED_BY_COLLEGE = "accepted_by_college"
    APPROVED_BY_BOTH = "approved_by_both"
    DECLINED = "declined"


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
    # Which specialty's dictionary this skill came from. One college teaches
    # several specialties, and a skill is only evidence for the one it belongs
    # to, so the key is kept rather than flattened away at load time.
    specialty: str = ""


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


class SkillSplit(Base):
    """One demanded skill, split into the part that lasts and the part that moves.

    "Siemens TIA Portal V18" splits into the stable core `plc_programming` - which
    a syllabus can teach for years - and the changing specifics "TIA Portal V18",
    which belong in a short course that can be rewritten when V19 lands.

    The split is produced by code from the product dictionary, so the same wording
    always splits the same way, and a methodist can correct it.
    """

    raw_text: str
    stable_core: str                      # canonical skill key of the lasting part
    stable_label: dict[str, str] = Field(default_factory=dict)
    changing: str = ""                    # "TIA Portal V18", empty when nothing moves
    kind: SkillKind = SkillKind.GENERAL
    vendor: str | None = None
    product: str | None = None
    version: str | None = None
    corrected_by_methodist: bool = False


class CompanyRequest(Base):
    """A company asking for a skill, alongside the vacancies and mentor reviews.

    A request is one company's voice: on its own it never makes a skill in demand
    (that still needs unique employers), but it is evidence, and it starts the
    conversation that ends in joint approval.
    """

    id: str
    company: str
    company_key: str | None = None
    contact: str | None = None
    region: str | None = None
    created_at: date | None = None
    title: str = ""
    text: str
    lang: Lang | None = None
    urgency: str | None = None            # the company's own words, never a score
    future_need: FutureNeed = FutureNeed.NOT_SURE
    status: RequestStatus = RequestStatus.NEW
    is_sample: bool = False
    skills: list[SkillMention] = Field(default_factory=list)
    splits: list[SkillSplit] = Field(default_factory=list)
    quotes: list[Quote] = Field(default_factory=list)


class StabilityBreakdown(Base):
    """How safe this skill is to write into a four-year programme (0-100).

    Computed in code, never by the model, and shown with its parts so a methodist
    can argue with it.
    """

    demand_points: int = 0          # max 30: 6 per unique employer, full at 5
    persistence_points: int = 0     # max 25: distinct months, full at 6
    future_points: int = 0          # max 25: companies that answered "yes"
    generality_points: int = 0      # max 20: straight from `kind`
    total: int = 0
    label: StabilityLabel = StabilityLabel.VOLATILE

    # What the points were counted from, so the breakdown can be shown and argued with
    unique_employers: int = 0
    distinct_months: int = 0
    history_months: int = 0         # months the whole dataset covers
    enough_history: bool = True     # False -> persistence is 0 and the UI says why
    future_companies: int = 0
    kind: SkillKind = SkillKind.GENERAL
    reasons: list[str] = Field(default_factory=list)


class RouteDecision(Base):
    """Syllabus, course or watch list - and why, in words the methodist can read."""

    route: Route
    reason: str = ""
    stability: StabilityBreakdown = Field(default_factory=StabilityBreakdown)
    confidence: ConfidenceBreakdown = Field(default_factory=ConfidenceBreakdown)
    also_syllabus_core: str | None = None  # stable core to add when the route is COURSE
    corrected_by_methodist: bool = False


class CourseSession(Base):
    id: str
    number: int
    title: str
    hours: float
    theory_hours: float = 0
    practice_hours: float = 0
    outcome: str = ""
    equipment: str = ""


class CourseOutline(Base):
    """A short course for the changing part of a skill.

    Deliberately small: it exists because the content will be out of date within a
    year or two, so it must be cheap to rewrite.
    """

    id: str
    skill_key: str
    title: str
    subtitle: str = ""
    lang: Lang = Lang.RU
    level: Level = Level.MIDDLE
    hours_total: float = 0
    sessions: list[CourseSession] = Field(default_factory=list)
    prerequisites: list[str] = Field(default_factory=list)
    assessment: str = ""
    practical_test: "PracticeTest | None" = None
    rationale: str = ""
    evidence: list[Evidence] = Field(default_factory=list)
    review_after: str = ""                # when to check it is still current
    warnings: list[Warning_] = Field(default_factory=list)


class ExistingCourse(Base):
    """A course the college (or a partner) already runs. Data, not AI output."""

    id: str
    title: str
    provider: str = ""
    url: str | None = None
    hours: float = 0
    level: Level | None = None
    lang: Lang | None = None
    skills: list[str] = Field(default_factory=list)
    updated_at: date | None = None
    is_sample: bool = False


class CourseMatch(Base):
    """An existing course measured against what the skill needs."""

    course: ExistingCourse
    score: float = 0
    covers: list[str] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    reason: str = ""
    good_enough: bool = False             # reuse it rather than build a new one


class CourseRecommendation(Base):
    """Reuse what exists, or build the outline - with the comparison shown."""

    skill_key: str
    matches: list[CourseMatch] = Field(default_factory=list)
    build_new: CourseOutline | None = None
    recommendation: str = ""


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

    # the new plan: what kind of skill this is, and where it should go
    split: SkillSplit | None = None
    stability: StabilityBreakdown = Field(default_factory=StabilityBreakdown)
    route: RouteDecision | None = None
    request_ids: list[str] = Field(default_factory=list)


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
        "age", "gender", "physical", "health", "citizenship", "appearance",
        "disability", "marital", "driving", "other",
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


class ExplanationPoint(Base):
    """One sentence of the answer, with the fact it rests on.

    `fact` is what code computed; `text` is how it is worded. Keeping them together
    means the screen can show the number beside the sentence, and a reviewer can
    see that the sentence did not invent it.
    """

    code: str                              # demand | coverage | confidence | stability | route | hours | locked
    text: str
    fact: str = ""


class Explanation(Base):
    """The answer to "Why?" - in sentences, grounded in verified evidence.

    Every number in it is computed in code; the model may only choose the wording,
    and a guard rejects wording that introduces a number the facts do not contain.
    With no model the templates below answer just as completely, which is why the
    "Why?" button never depends on the network.
    """

    skill_key: str
    headline: str = ""
    paragraph: str = ""                    # the same answer as prose, when a model wrote it
    why: list[ExplanationPoint] = Field(default_factory=list)
    what_changes: list[str] = Field(default_factory=list)
    what_does_not_change: list[str] = Field(default_factory=list)
    sources: list[Evidence] = Field(default_factory=list)
    stability_label: str = ""
    recheck_after: str = ""                # ISO date: when to look at this again
    lang: Lang = Lang.RU
    wording_from: str = "template"         # template | model


class AIResult(Base):
    """Uniform envelope so the UI always has a loading/empty/error story."""

    ok: bool = True
    meta: AIMeta = Field(default_factory=AIMeta)
    data: Any = None
    dropped_quotes: int = 0
    warnings: list[Warning_] = Field(default_factory=list)


CourseOutline.model_rebuild()
Vacancy.model_rebuild()
Suggestion.model_rebuild()
PracticeTask.model_rebuild()
