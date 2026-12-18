# -*- coding: utf-8 -*-
"""Load the labelled sample dataset into the database.

Everything created here has is_sample=True so the UI can label it
"sample data" and real imports can replace it (see reset_samples()).
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (
    EmployerTest,
    ImportBatch,
    LearningOutcome,
    MentorReview,
    MentorReviewSkill,
    Module,
    Region,
    Skill,
    Specialty,
    Syllabus,
    Teacher,
    TestTask,
    Topic,
    Vacancy,
    VacancySkill,
)
from ..services.dedupe import mark_duplicates
from ..services.inclusivity import scan_text
from ..services.quotes import verify_quote
from ..services.skills import match_skill
from .sample_people import MENTOR_REVIEWS, TEACHERS
from .sample_syllabus import SYLLABUS
from .sample_test import EMPLOYER_TEST
from .sample_vacancies import VACANCIES
from .vocabulary import SKILLS

REGIONS = [
    {"code": "atyrau", "name_en": "Atyrau", "name_ru": "Атырау", "name_kk": "Атырау"},
    {"code": "astana", "name_en": "Astana", "name_ru": "Астана", "name_kk": "Астана"},
    {"code": "aktobe", "name_en": "Aktobe", "name_ru": "Актобе", "name_kk": "Ақтөбе"},
    {"code": "mangystau", "name_en": "Mangystau", "name_ru": "Мангистау", "name_kk": "Маңғыстау"},
]

SPECIALTIES = [
    {
        "code": "industrial_automation",
        "name_en": "Industrial Automation",
        "name_ru": "Автоматизация технологических процессов",
        "name_kk": "Технологиялық процестерді автоматтандыру",
    },
    {
        "code": "electrical_equipment",
        "name_en": "Electrical Equipment Maintenance",
        "name_ru": "Техническое обслуживание электрооборудования",
        "name_kk": "Электр жабдықтарына техникалық қызмет көрсету",
    },
    {
        "code": "informatics",
        "name_en": "Informatics",
        "name_ru": "Информатика",
        "name_kk": "Информатика",
    },
]


def _date(days_ago: int | None) -> dt.date | None:
    """Resolve a relative sample date against the demo's own "as of" date.

    Shared with the AI layer, which reads the same `days_ago` values from the same
    file. If one side anchored to the real clock and the other to a fixed date, the
    same advert would be a different age on the two screens and every score that
    reads an age would differ. Change SAMPLE_TODAY to move the demo's date.
    """
    from app.ai.demo import SAMPLE_TODAY

    if days_ago is None:
        return None
    return SAMPLE_TODAY - dt.timedelta(days=days_ago)


def seed_catalog(db: Session) -> None:
    for r in REGIONS:
        if not db.scalar(select(Region).where(Region.code == r["code"])):
            db.add(Region(**r, is_sample=True))
    for s in SPECIALTIES:
        if not db.scalar(select(Specialty).where(Specialty.code == s["code"])):
            db.add(Specialty(**s, is_sample=True))
    for s in SKILLS:
        if not db.scalar(select(Skill).where(Skill.key == s["key"])):
            db.add(Skill(
                key=s["key"], name_en=s["name_en"], name_ru=s["name_ru"],
                name_kk=s["name_kk"], aliases=s.get("aliases", []),
                category=s.get("category"), is_sample=True,
            ))
    db.flush()


def seed_syllabus(db: Session) -> Syllabus:
    region = db.scalar(select(Region).where(Region.code == "atyrau"))
    specialty = db.scalar(select(Specialty).where(Specialty.code == "industrial_automation"))
    raw_lines = [SYLLABUS["title"], ""]
    syl = Syllabus(
        title=SYLLABUS["title"],
        region_id=region.id if region else None,
        specialty_id=specialty.id if specialty else None,
        source_type="text",
        source_filename="sample_syllabus.txt",
        language=SYLLABUS["language"],
        extraction_confirmed=True,
        is_sample=True,
    )
    db.add(syl)
    db.flush()
    for mi, m in enumerate(SYLLABUS["modules"]):
        module = Module(
            syllabus_id=syl.id, code=m["code"], title=m["title"], position=mi,
            theory_hours=m["theory_hours"], practice_hours=m["practice_hours"],
        )
        db.add(module)
        db.flush()
        raw_lines.append(f'{m["title"]} — теория {m["theory_hours"]} ч, практика {m["practice_hours"]} ч')
        for ti, t in enumerate(m["topics"]):
            db.add(Topic(module_id=module.id, title=t["title"], hours=t["hours"],
                         position=ti, skill_key=t.get("skill_key")))
            raw_lines.append(f'  Тема: {t["title"]} — {t["hours"]} ч')
        for oi, o in enumerate(m["outcomes"]):
            db.add(LearningOutcome(module_id=module.id, text=o["text"],
                                   level=o.get("level"), position=oi))
            raw_lines.append(f'  Результат обучения: {o["text"]}')
        raw_lines.append("")
    syl.raw_text = "\n".join(raw_lines)
    db.flush()
    return syl


def seed_vacancies(db: Session, items: list[dict] | None = None) -> int:
    batch = ImportBatch(kind="vacancies", source="sample", filename="sample_vacancies.py",
                        note="sample data")
    db.add(batch)
    db.flush()
    created: list[Vacancy] = []
    from ..services.text import employer_key as _ek

    for item in (VACANCIES if items is None else items):
        raw_text = "\n".join(item["lines"])
        v = Vacancy(
            batch_id=batch.id,
            external_id=item.get("external_id"),
            title=item["title"],
            employer=item["employer"],
            employer_key=_ek(item["employer"]),
            region=item.get("region"),
            specialty_code=item.get("specialty_code") or None,
            date_posted=_date(item.get("days_ago")),
            experience=item.get("experience"),
            required_level=item.get("required_level"),
            tools=item.get("tools", []),
            certificates=item.get("certificates", []),
            source_url=item.get("source_url"),
            raw_text=raw_text,
            language=item.get("language", "ru"),
            relevant=item.get("relevant", True),
            relevance_reason=item.get(
                "relevance_reason",
                "Профиль вакансии соответствует специальности и региону.",
            ),
            inclusivity_flags=scan_text(raw_text),
            is_sample=True,
        )
        db.add(v)
        db.flush()
        for skill_key, level, line_idx in item["skills"]:
            quote = item["lines"][line_idx]
            ok = verify_quote(quote, raw_text)
            m = match_skill(db, skill_key.replace("_", " "), create=False) \
                or match_skill(db, skill_key, create=True)
            db.add(VacancySkill(
                vacancy_id=v.id,
                skill_id=m.skill.id if m else None,
                raw_name=skill_key,
                level=level,
                quote=quote if ok else None,
                quote_verified=ok,
                quote_language=item.get("language", "ru"),
            ))
        created.append(v)
    db.flush()
    # Duplicate detection runs over this specialty's own adverts together with
    # whatever is already stored for it: a repost is a duplicate of the advert it
    # repeats, never of another trade's.
    for code in {v.specialty_code for v in created}:
        peers = db.query(Vacancy).filter(Vacancy.specialty_code == code).all()
        mark_duplicates(db, peers)
    db.flush()
    return len(created)


def catch_up_vacancies(db: Session) -> dict:
    """Bring a database seeded by an earlier version up to the current sample.

    Two things can be missing: the specialty label on adverts stored before
    vacancies carried one, and a specialty's adverts added since. Neither is
    filled in by `seed_vacancies`, which only runs when there are no sample
    adverts at all, so an existing demo database would have stayed on the old
    set for good. Nothing is overwritten: only a missing label is written, and
    only an advert whose id is not already stored is added.
    """
    stored = {v.external_id: v for v in
              db.query(Vacancy).filter(Vacancy.is_sample.is_(True)).all()}
    labelled = 0
    for item in VACANCIES:
        row = stored.get(item["external_id"])
        if row is not None and not row.specialty_code and item.get("specialty_code"):
            row.specialty_code = item["specialty_code"]
            labelled += 1
    missing = [i for i in VACANCIES if i["external_id"] not in stored]
    added = seed_vacancies(db, missing) if missing else 0
    if labelled or added:
        db.flush()
    return {"labelled": labelled, "added": added}


def seed_mentor_reviews(db: Session) -> int:
    for item in MENTOR_REVIEWS:
        text = "\n".join(item["lines"])
        r = MentorReview(
            mentor_name=item["mentor_name"], employer=item.get("employer"),
            region=item.get("region"), date=_date(item.get("days_ago")),
            text=text, language=item.get("language", "ru"), is_sample=True,
        )
        db.add(r)
        db.flush()
        for skill_key, line_idx in item["skills"]:
            quote = item["lines"][line_idx]
            ok = verify_quote(quote, text)
            m = match_skill(db, skill_key, create=True)
            db.add(MentorReviewSkill(
                review_id=r.id, skill_id=m.skill.id if m else None,
                raw_name=skill_key, quote=quote if ok else None, quote_verified=ok,
            ))
    db.flush()
    return len(MENTOR_REVIEWS)


def seed_teachers(db: Session) -> int:
    for t in TEACHERS:
        db.add(Teacher(**t, is_sample=True))
    db.flush()
    return len(TEACHERS)


def seed_employer_test(db: Session, syllabus: Syllabus) -> EmployerTest:
    data = EMPLOYER_TEST
    raw_text = "\n".join(f'{t["n"]}. {t["text"]} ({t["points"]} баллов)' for t in data["tasks"])
    test = EmployerTest(
        company=data["company"], position=data.get("position"),
        date=_date(data.get("days_ago")), passing_score=data.get("passing_score"),
        permission_confirmed=True, permission_note=data.get("permission_note"),
        source_type="text", source_filename="sample_employer_test.txt",
        raw_text=raw_text, language=data.get("language", "ru"), is_sample=True,
    )
    db.add(test)
    db.flush()
    modules = {m.code: m for m in syllabus.modules}
    for t in data["tasks"]:
        m = match_skill(db, t["skill"], create=True)
        quote = t["text"]
        db.add(TestTask(
            test_id=test.id, number=t["n"], text=t["text"], points=t["points"],
            skill_id=m.skill.id if m else None, raw_skill=t["skill"], level=t["level"],
            module_id=modules[t["module"]].id if t.get("module") in modules else None,
            quote=quote if verify_quote(quote, raw_text) else None,
            quote_verified=verify_quote(quote, raw_text),
            status=t["status"], explanation=t.get("explanation"),
        ))
    db.flush()
    return test


def seed_all(db: Session) -> dict:
    """Idempotent per kind: restores only the sample data that is missing,
    so resetting just the vacancies can be undone without wiping the rest."""
    seed_catalog(db)
    report: dict = {"label": "sample data", "restored": [], "kept": []}

    syl = db.scalar(select(Syllabus).where(Syllabus.is_sample.is_(True)))
    if syl is None:
        syl = seed_syllabus(db)
        report["restored"].append("syllabus")
    else:
        report["kept"].append("syllabus")

    if db.query(Vacancy).filter(Vacancy.is_sample.is_(True)).count() == 0:
        report["vacancies"] = seed_vacancies(db)
        report["restored"].append("vacancies")
    else:
        report["kept"].append("vacancies")
        caught_up = catch_up_vacancies(db)
        if caught_up["labelled"] or caught_up["added"]:
            report["vacancies_caught_up"] = caught_up

    if db.query(MentorReview).filter(MentorReview.is_sample.is_(True)).count() == 0:
        report["mentor_reviews"] = seed_mentor_reviews(db)
        report["restored"].append("mentor_reviews")
    else:
        report["kept"].append("mentor_reviews")

    if db.query(Teacher).filter(Teacher.is_sample.is_(True)).count() == 0:
        report["teachers"] = seed_teachers(db)
        report["restored"].append("teachers")
    else:
        report["kept"].append("teachers")

    test = db.scalar(select(EmployerTest).where(EmployerTest.is_sample.is_(True)))
    if test is None:
        test = seed_employer_test(db, syl)
        report["restored"].append("employer_test")
    else:
        report["kept"].append("employer_test")

    from ..models import CompanyRequest
    if db.query(CompanyRequest).filter(CompanyRequest.is_sample.is_(True)).count() == 0:
        report["company_requests"] = seed_company_requests(db)
        report["restored"].append("company_requests")
    else:
        report["kept"].append("company_requests")

    db.commit()
    report["status"] = "seeded" if report["restored"] else "already_seeded"
    report["syllabus_id"] = syl.id
    report["employer_test_id"] = test.id
    return report


def reset_samples(db: Session, *, kinds: list[str] | None = None) -> dict:
    """Remove sample rows so real data can take their place."""
    kinds = kinds or ["vacancies", "mentor_reviews", "teachers", "tests", "syllabus"]
    removed: dict[str, int] = {}
    if "vacancies" in kinds:
        rows = db.query(Vacancy).filter(Vacancy.is_sample.is_(True)).all()
        removed["vacancies"] = len(rows)
        for r in rows:
            db.delete(r)
    if "mentor_reviews" in kinds:
        rows = db.query(MentorReview).filter(MentorReview.is_sample.is_(True)).all()
        removed["mentor_reviews"] = len(rows)
        for r in rows:
            db.delete(r)
    if "teachers" in kinds:
        rows = db.query(Teacher).filter(Teacher.is_sample.is_(True)).all()
        removed["teachers"] = len(rows)
        for r in rows:
            db.delete(r)
    if "tests" in kinds:
        rows = db.query(EmployerTest).filter(EmployerTest.is_sample.is_(True)).all()
        removed["employer_tests"] = len(rows)
        for r in rows:
            db.delete(r)
    if "syllabus" in kinds:
        rows = db.query(Syllabus).filter(Syllabus.is_sample.is_(True)).all()
        removed["syllabi"] = len(rows)
        for r in rows:
            db.delete(r)
    db.commit()
    return {"removed": removed}


def seed_company_requests(db: Session) -> int:
    """Sample company requests, dated relative to today so the 12-month
    window and the persistence signal always have something to read."""
    import datetime as dt

    from ..models import CompanyRequest
    from ..routers.stability import link_skills
    from ..services.text import employer_key
    from .sample_requests import SAMPLE_REQUESTS

    made = 0
    for item in SAMPLE_REQUESTS:
        # The date is resolved in sample_requests.py, against the same reference the
        # AI layer uses, so a request is the same age on both screens.
        text = "\n".join(item["lines"])
        row = CompanyRequest(
            company=item["company"], company_key=employer_key(item["company"]),
            position=item["position"], region=item["region"],
            date=item["date"],
            text=text, language=item["language"],
            future_need=item["future_need"], relevant=True, is_sample=True,
        )
        db.add(row)
        db.flush()
        link_skills(db, row)
        made += 1
    db.commit()
    return made
