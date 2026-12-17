# -*- coding: utf-8 -*-
"""Employer tests: analysis, readiness and practice-test generation.

Readiness is computed in scoring.test_readiness - never by the LLM.
A skill seen in a test adds evidence only; demand still comes from vacancies.
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy.orm import Session

from ..models import (
    ChangeProposal,
    EmployerTest,
    Module,
    PracticeTask,
    PracticeTest,
    Skill,
    SkillGap,
    Syllabus,
    TestTask,
)
from . import llm
from .ai_schemas import AnalyzedTest, PracticeTestOut
from .quotes import verify_quote
from .scoring import test_readiness
from .skills import match_skill, skill_mentioned_in

TASK_SPLIT_MIN_LEN = 12


def split_tasks(raw_text: str) -> list[dict]:
    """Rule-based task splitting: numbered lines, optional '(N баллов)'."""
    import re

    # A task line is a number plus punctuation, optionally behind a label word
    # ("Задание 1.", "Тапсырма 2)", "Task 3:"). The punctuation stays required,
    # so a continuation line that happens to start with a number ("220 В ...")
    # does not open a new task.
    labels = r"(?:задани\w*|задач\w*|вопрос\w*|тапсырма|сұрақ|сурак|task|question|item)"
    pattern = re.compile(
        rf"^\s*(?:{labels}\s*)?\N{{NUMBER SIGN}}?\s*(\d{{1,2}})\s*[.)\]:-]\s*(.+)$",
        re.IGNORECASE,
    )
    points_re = re.compile(r"\((\d+(?:[.,]\d+)?)\s*(?:балл\w*|points?|ұпай)\)", re.IGNORECASE)
    tasks: list[dict] = []
    current: dict | None = None
    for line in (raw_text or "").splitlines():
        m = pattern.match(line)
        if m:
            current = {"number": int(m.group(1)), "text": m.group(2).strip(),
                       "points": None}
            tasks.append(current)
        elif current and len(line.strip()) > TASK_SPLIT_MIN_LEN:
            current["text"] += " " + line.strip()

    # points may sit on a continuation line, so read them from the full text
    for task in tasks:
        pm = points_re.search(task["text"])
        if pm:
            task["points"] = float(pm.group(1).replace(",", "."))
            task["text"] = points_re.sub("", task["text"]).strip()
    return tasks


def analyze_test(
    db: Session,
    test: EmployerTest,
    syllabus: Syllabus | None,
    *,
    language: str = "ru",
) -> dict:
    """Classify each task: skill, level, module, quote and coverage status.

    A status the methodist has overridden is never changed.
    """
    modules = {m.code: m for m in (syllabus.modules if syllabus else [])}
    taught_text = {
        m.code: " ".join([m.title] + [t.title for t in m.topics]
                         + [o.text for o in m.outcomes])
        for m in (syllabus.modules if syllabus else [])
    }

    changed = 0
    for task in test.tasks:
        if task.status_overridden:
            continue
        skill = db.get(Skill, task.skill_id) if task.skill_id else None
        if skill is None and task.raw_skill:
            m = match_skill(db, task.raw_skill, create=True)
            skill = m.skill if m else None
            task.skill_id = skill.id if skill else None
        if skill is None:
            for s in db.query(Skill).all():
                if skill_mentioned_in(task.text, s):
                    skill = s
                    task.skill_id = s.id
                    break
        # which module teaches it
        if task.module_id is None and skill is not None:
            for code, text in taught_text.items():
                if skill_mentioned_in(text, skill):
                    task.module_id = modules[code].id
                    break
        # coverage status
        if skill is not None and syllabus is not None:
            gap = db.query(SkillGap).filter(
                SkillGap.syllabus_id == syllabus.id, SkillGap.skill_id == skill.id
            ).one_or_none()
            if gap is not None and gap.status in ("covered", "learned_in_practice"):
                status = "covered"
            elif task.module_id is not None:
                status = "partly"
            else:
                status = "not_covered"
            if status != task.status:
                task.status = status
                changed += 1
            if not task.explanation:
                task.explanation = {
                    "covered": "Навык покрыт темами учебной программы.",
                    "partly": "Навык затрагивается, но задание требует более глубокой проработки.",
                    "not_covered": "В учебной программе нет темы, покрывающей это задание.",
                }[status]
        if task.quote and not verify_quote(task.quote, test.raw_text):
            task.quote = None
            task.quote_verified = False
    db.commit()
    readiness = test_readiness(test.tasks)
    return {"test_id": test.id, "tasks": len(test.tasks),
            "statuses_changed": changed, "readiness": readiness.as_dict()}


def readiness_report(db: Session, test: EmployerTest, syllabus: Syllabus | None) -> dict:
    """Readiness now vs. readiness if the accepted changes are applied."""
    before = test_readiness(test.tasks)

    projected: dict[int, str] = {}
    if syllabus is not None:
        accepted_skill_ids: set[int] = set()
        for p in db.query(ChangeProposal).filter(
            ChangeProposal.syllabus_id == syllabus.id,
            ChangeProposal.status == "accepted",
        ).all():
            gap = db.get(SkillGap, p.gap_id) if p.gap_id else None
            if gap:
                accepted_skill_ids.add(gap.skill_id)
            key = (p.payload or {}).get("skill_key")
            if key:
                sk = db.query(Skill).filter(Skill.key == key).one_or_none()
                if sk:
                    accepted_skill_ids.add(sk.id)
        for t in test.tasks:
            if t.status != "covered" and t.skill_id in accepted_skill_ids:
                projected[t.id] = "covered"
    after = test_readiness(test.tasks, overrides=projected)

    return {
        "test_id": test.id,
        "company": test.company,
        "position": test.position,
        "passing_score": test.passing_score,
        "before": before.as_dict(),
        "after": after.as_dict(),
        "tasks_projected_covered": len(projected),
        "disclaimer_key": "tests.readiness_disclaimer",
    }


def propose_changes_for_test(
    db: Session,
    test: EmployerTest,
    syllabus: Syllabus,
    *,
    language: str = "ru",
) -> dict:
    """For tasks not fully covered, suggest syllabus changes (Accept/Edit/Reject)."""
    from .gaps import best_module_for, build_evidence, skill_plan

    created = 0
    handled: set[int] = set()
    for task in test.tasks:
        if task.status == "covered" or task.skill_id is None or task.skill_id in handled:
            continue
        handled.add(task.skill_id)
        skill = db.get(Skill, task.skill_id)
        if skill is None:
            continue
        gap = db.query(SkillGap).filter(
            SkillGap.syllabus_id == syllabus.id, SkillGap.skill_id == skill.id
        ).one_or_none()
        if gap is None:
            gap = SkillGap(
                syllabus_id=syllabus.id, skill_id=skill.id, status="to_add",
                status_reason=f"Навык встречается в тесте работодателя «{test.company}»",
            )
            db.add(gap)
            db.flush()
        existing = db.query(ChangeProposal).filter(
            ChangeProposal.syllabus_id == syllabus.id,
            ChangeProposal.gap_id == gap.id,
        ).first()
        if existing is not None:
            continue

        plan, _src = skill_plan(db, skill, language=language)
        level = task.level or plan.recommended_level
        lp = next((l for l in plan.levels if l.level == level), None)
        module = best_module_for(db, syllabus, skill, plan.suggested_module_code)
        payload = {
            "module_id": module.id if module else None,
            "module_code": module.code if module else None,
            "topic_title": plan.suggested_topic_title or skill.name_ru,
            "theory_hours": lp.theory_hours if lp else 0,
            "practice_hours": lp.practice_hours if lp else 0,
            "hours": (lp.theory_hours + lp.practice_hours) if lp else 0,
            "learning_outcome": lp.learning_outcome if lp else "",
            "lesson_plan": lp.lesson_plan if lp else [],
            "assessment_task": lp.assessment_task if lp else "",
            "rubric": [r.model_dump() for r in lp.rubric] if lp else [],
            "adaptations": [a.model_dump() for a in lp.adaptations] if lp else [],
            "skill_key": skill.key,
            "from_test_task": task.number,
        }
        evidence = build_evidence(db, syllabus, skill)
        db.add(ChangeProposal(
            syllabus_id=syllabus.id, gap_id=gap.id, origin="test", kind="add_topic",
            module_id=module.id if module else None, payload=payload,
            original_payload=payload,
            title=f"Добавить тему «{payload['topic_title']}» (задание {task.number} теста)",
            rationale=(f"Задание {task.number} теста компании «{test.company}» требует "
                       f"навык «{skill.name_ru}», который программа покрывает не полностью."),
            evidence=evidence, level=level, status="pending",
        ))
        created += 1
    db.commit()
    return {"proposals_created": created}


def generate_practice_test(
    db: Session,
    test: EmployerTest,
    *,
    language: str = "ru",
) -> PracticeTest:
    """New tasks for the same skills and levels. The company's tasks are never
    copied: generated text is checked against the source and rejected if it
    repeats a task."""
    skills_levels = [
        {"skill": (db.get(Skill, t.skill_id).name_ru if t.skill_id else t.raw_skill or ""),
         "level": t.level or "Middle"}
        for t in test.tasks
    ]
    prompt = (
        "Create NEW practice tasks for a college practice test. "
        f"Write them in language code '{language}'. "
        "Cover exactly these skills and levels, one task each: "
        f"{skills_levels}. "
        "Do not copy, paraphrase or quote the company's tasks - write different "
        "situations with the same skill and level. Give a short grading rubric "
        "for each task."
    )
    answer, source = llm.ask("practice_test__default", PracticeTestOut, prompt=prompt)

    pt = PracticeTest(
        source_test_id=test.id,
        title=answer.title or f"Тренировочный тест по материалам «{test.company}»",
        language=language,
    )
    db.add(pt)
    db.flush()

    source_norm = [t.text.lower() for t in test.tasks]
    number = 0
    for item in answer.tasks:
        text = (item.text or "").strip()
        if not text:
            continue
        if any(text.lower() in s or s in text.lower() for s in source_norm):
            continue                      # never reuse the employer's task
        m = match_skill(db, item.skill, create=True)
        number += 1
        db.add(PracticeTask(
            practice_test_id=pt.id, number=number, text=text,
            skill_id=m.skill.id if m else None, level=item.level,
            points=item.points or 1.0, rubric=item.rubric,
        ))
    db.commit()
    return pt


def record_practice_results(
    db: Session,
    practice_test_id: int | None,
    results: list[dict],
) -> dict:
    """Anonymous aggregated results: average score per skill. Shown separately
    from readiness - it is not a prediction of student results."""
    from ..models import PracticeResult

    stored = 0
    for item in results:
        m = match_skill(db, item.get("skill", ""), create=True)
        db.add(PracticeResult(
            practice_test_id=practice_test_id,
            skill_id=m.skill.id if m else None,
            raw_skill=item.get("skill"),
            average_score=float(item.get("average_score", 0)),
            students_count=item.get("students_count"),
            recorded_at=dt.datetime.now(dt.timezone.utc),
        ))
        stored += 1
    db.commit()
    return {"stored": stored, "anonymous": True,
            "note": "Средние баллы по навыкам; индивидуальные результаты не хранятся."}
