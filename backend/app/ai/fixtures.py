"""Loading sample data. Sample rows are always flagged so the UI can label them."""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

from app.ai.schemas import Vacancy

DEMO_DIR = Path(__file__).resolve().parents[3] / "data" / "demo"


def load_sample_vacancies(
    path: Path | None = None, *, today: "date | None" = None
) -> list[Vacancy]:
    """The sample adverts, as the pipelines see them.

    The file is the one source both sides read: `app/seed/` stores its `lines` and
    `skills` as labelled ground truth, and this loader joins the lines into the
    `raw_text` the extraction pipeline works from, so the AI layer and the database
    see the same adverts. The labels are deliberately not used here - extraction has
    to find the skills itself - which makes them a check on it.

    Dates are stored as `days_ago` so the sample never goes stale. `today` is the
    reference date they are resolved against; it defaults to the fixed sample date,
    not to the real one, so the CLI and the tests are reproducible.
    """
    from app.ai.demo import SAMPLE_TODAY

    source = path or DEMO_DIR / "vacancies.sample.json"
    payload = json.loads(source.read_text(encoding="utf-8"))
    reference = today or SAMPLE_TODAY
    rows = []
    for row in payload["vacancies"]:
        row = dict(row)
        lines = row.pop("lines", None)
        row.pop("skills", None)          # ground truth, not input
        if lines is not None:
            row["raw_text"] = "\n".join(lines)
        days = row.pop("days_ago", None)
        if days is not None:
            row["posted_at"] = (reference - timedelta(days=days)).isoformat()
        rows.append(Vacancy.model_validate(row))
    return rows


def sample_vacancy_labels(path: Path | None = None) -> dict[str, list[tuple[str, str]]]:
    """The labelled skills per advert: {vacancy id: [(skill key, level), ...]}.

    What a person said each advert asks for, for measuring extraction against.
    """
    source = path or DEMO_DIR / "vacancies.sample.json"
    payload = json.loads(source.read_text(encoding="utf-8"))
    return {
        row["id"]: [(skill[0], skill[1]) for skill in row.get("skills", [])]
        for row in payload["vacancies"]
    }


def load_sample_syllabus(path: Path | None = None) -> "Syllabus":
    from app.ai.schemas import Syllabus

    source = path or DEMO_DIR / "syllabus.sample.json"
    payload = json.loads(source.read_text(encoding="utf-8"))
    return Syllabus.model_validate(payload["syllabus"])


def load_sample_mentor_reviews(path: Path | None = None) -> list["MentorReview"]:
    from app.ai.schemas import MentorReview

    source = path or DEMO_DIR / "mentor_reviews.sample.json"
    payload = json.loads(source.read_text(encoding="utf-8"))
    return [MentorReview.model_validate(row) for row in payload["reviews"]]


def load_sample_employer_test(path: Path | None = None) -> "EmployerTest":
    from app.ai.schemas import EmployerTest

    source = path or DEMO_DIR / "employer_test.sample.json"
    payload = json.loads(source.read_text(encoding="utf-8"))
    return EmployerTest.model_validate(payload["test"])


def load_sample_teachers(path: Path | None = None) -> list["Teacher"]:
    from app.ai.schemas import Teacher

    source = path or DEMO_DIR / "teachers.sample.json"
    payload = json.loads(source.read_text(encoding="utf-8"))
    return [Teacher.model_validate(row) for row in payload["teachers"]]


def load_sample_requests(
    path: Path | None = None, *, today: "date | None" = None
) -> list["CompanyRequest"]:
    """The sample company requests, from the file the database seed also reads.

    Like the vacancies: `lines` are joined into the text the pipeline reads, and
    `months_ago` is resolved against the same reference date, so a request is the
    same age on both screens.
    """
    from app.ai.demo import SAMPLE_TODAY
    from app.ai.schemas import CompanyRequest

    source = path or DEMO_DIR / "company_requests.sample.json"
    payload = json.loads(source.read_text(encoding="utf-8"))
    reference = today or SAMPLE_TODAY
    rows = []
    for row in payload["requests"]:
        row = dict(row)
        lines = row.pop("lines", None)
        if lines is not None:
            row["text"] = "\n".join(lines)
            row.setdefault("title", lines[0])
        months = row.pop("months_ago", None)
        if months is not None:
            row["created_at"] = _months_before(reference, months).isoformat()
        if "language" in row:
            row["lang"] = row.pop("language")
        rows.append(CompanyRequest.model_validate(row))
    return rows


def _months_before(reference: "date", months: int) -> "date":
    month, year = reference.month - months, reference.year
    while month <= 0:
        month += 12
        year -= 1
    day = min(reference.day, 28)
    return date(year, month, day)


def load_sample_courses(path: Path | None = None) -> list["ExistingCourse"]:
    from app.ai.schemas import ExistingCourse

    source = path or DEMO_DIR / "courses.sample.json"
    payload = json.loads(source.read_text(encoding="utf-8"))
    return [ExistingCourse.model_validate(row) for row in payload["courses"]]


def sample_region(path: Path | None = None) -> str | None:
    """The region the sample set is about, so callers need not hardcode "Атырау"."""
    source = path or DEMO_DIR / "vacancies.sample.json"
    return json.loads(source.read_text(encoding="utf-8")).get("region")
