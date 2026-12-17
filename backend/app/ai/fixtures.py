"""Loading sample data. Sample rows are always flagged so the UI can label them."""
from __future__ import annotations

import json
from pathlib import Path

from app.ai.schemas import Vacancy

DEMO_DIR = Path(__file__).resolve().parents[3] / "data" / "demo"


def load_sample_vacancies(path: Path | None = None) -> list[Vacancy]:
    source = path or DEMO_DIR / "vacancies.sample.json"
    payload = json.loads(source.read_text(encoding="utf-8"))
    return [Vacancy.model_validate(row) for row in payload["vacancies"]]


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


def load_sample_requests(path: Path | None = None) -> list["CompanyRequest"]:
    from app.ai.schemas import CompanyRequest

    source = path or DEMO_DIR / "company_requests.sample.json"
    payload = json.loads(source.read_text(encoding="utf-8"))
    return [CompanyRequest.model_validate(row) for row in payload["requests"]]


def load_sample_courses(path: Path | None = None) -> list["ExistingCourse"]:
    from app.ai.schemas import ExistingCourse

    source = path or DEMO_DIR / "courses.sample.json"
    payload = json.loads(source.read_text(encoding="utf-8"))
    return [ExistingCourse.model_validate(row) for row in payload["courses"]]
