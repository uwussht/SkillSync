# -*- coding: utf-8 -*-
"""Stability score: the arithmetic, the window, and who decides.

Every number here is produced in code. The LLM only splits a skill.
"""
from __future__ import annotations

import datetime as dt

import pytest

from app.models import CompanyRequest, Skill, SkillClassification, Vacancy
from app.services import stability, stability_config as cfg
from app.services.text import employer_key

TODAY = dt.date(2026, 12, 17)


def make_skill(db, key="plc_diagnostics_x", name="Диагностика ПЛК"):
    skill = Skill(key=key, name_en=name, name_ru=name, name_kk=name,
                  aliases=[name], category="automation", is_sample=False)
    db.add(skill)
    db.flush()
    return skill


def add_vacancy(db, skill, employer, when, *, relevant=True, duplicate_of=None):
    v = Vacancy(title="Инженер", employer=employer, employer_key=employer_key(employer),
                region="Атырау", date_posted=when, raw_text=skill.name_ru,
                relevant=relevant, duplicate_of_id=duplicate_of, is_sample=False)
    db.add(v)
    db.flush()
    return v


def add_request(db, skill, company, when, future_need="not_sure"):
    r = CompanyRequest(company=company, company_key=employer_key(company),
                       date=when, text=skill.name_ru, future_need=future_need,
                       relevant=True, is_sample=False)
    db.add(r)
    db.flush()
    return r


def give_dataset_history(db, months=6):
    """Background evidence for another skill, so "not enough history" does not
    mask the signal under test."""
    other = make_skill(db, key="background_skill", name="Фоновый навык импорта")
    for m in range(months):
        add_vacancy(db, other, f"ТОО Фон {m}", months_back(m + 1))
    db.flush()


def months_back(n: int) -> dt.date:
    month, year = TODAY.month - n, TODAY.year
    while month <= 0:
        month += 12
        year -= 1
    return dt.date(year, month, 10)


# --------------------------------------------------------------------------- #
# Arithmetic
# --------------------------------------------------------------------------- #
def test_halves_round_up():
    assert stability.round_half_up(8.5) == 9
    assert stability.round_half_up(8.4) == 8
    assert stability.round_half_up(20.833) == 21
    assert stability.round_half_up(12.5) == 13


def test_the_four_maxima_add_up_to_one_hundred():
    assert cfg.DEMAND_MAX + cfg.PERSISTENCE_MAX + cfg.FUTURE_MAX + cfg.GENERALITY_MAX == 100
    assert cfg.TOTAL_MAX == 100


@pytest.mark.parametrize("employers,expected", [(0, 0), (1, 6), (3, 18), (5, 30), (9, 30)])
def test_demand_is_six_points_per_unique_employer_full_at_five(db, employers, expected):
    skill = make_skill(db)
    for i in range(employers):
        add_vacancy(db, skill, f"ТОО Компания {i}", months_back(1))
    db.commit()
    s = stability.compute_signals(db, skill, skill_type="general", today=TODAY)
    assert s.unique_employers == employers
    assert s.demand_points == expected


def test_demand_counts_employers_not_vacancies(db):
    skill = make_skill(db)
    for _ in range(4):
        add_vacancy(db, skill, "ТОО Один работодатель", months_back(1))
    db.commit()
    s = stability.compute_signals(db, skill, skill_type="general", today=TODAY)
    assert s.unique_employers == 1
    assert s.demand_points == cfg.DEMAND_POINTS_PER_EMPLOYER


@pytest.mark.parametrize("months,expected", [(1, 4), (2, 8), (3, 13), (4, 17), (6, 25), (9, 25)])
def test_persistence_is_months_out_of_six(db, months, expected):
    skill = make_skill(db)
    give_dataset_history(db)
    for m in range(months):
        add_vacancy(db, skill, f"ТОО Компания {m}", months_back(m + 1))
    db.commit()
    s = stability.compute_signals(db, skill, skill_type="general", today=TODAY)
    assert s.distinct_months == months
    assert s.persistence_points == expected


def test_too_little_history_scores_zero_persistence_and_says_so(db):
    skill = make_skill(db)
    add_vacancy(db, skill, "ТОО Один", months_back(1))
    add_vacancy(db, skill, "ТОО Два", months_back(2))
    db.commit()
    s = stability.compute_signals(db, skill, skill_type="general", today=TODAY)
    assert s.history_months == 2
    assert s.enough_history is False
    assert s.persistence_points == 0


@pytest.mark.parametrize("yes_companies,expected", [(0, 0), (1, 9), (2, 17), (3, 25), (5, 25)])
def test_future_need_counts_only_companies_that_said_yes(db, yes_companies, expected):
    skill = make_skill(db)
    for i in range(yes_companies):
        add_request(db, skill, f"ТОО Да {i}", months_back(1), future_need="yes")
    add_request(db, skill, "ТОО Нет", months_back(1), future_need="no")
    add_request(db, skill, "ТОО Не уверены", months_back(1), future_need="not_sure")
    db.commit()
    s = stability.compute_signals(db, skill, skill_type="general", today=TODAY)
    assert s.future_companies == yes_companies
    assert s.future_points == expected


@pytest.mark.parametrize("skill_type,expected", [
    ("general", 20), ("mixed", 10), ("product_specific", 0), ("company_internal", 0),
])
def test_generality_points_follow_the_type(db, skill_type, expected):
    skill = make_skill(db)
    db.commit()
    s = stability.compute_signals(db, skill, skill_type=skill_type, today=TODAY)
    assert s.generality_points == expected


# --------------------------------------------------------------------------- #
# What counts
# --------------------------------------------------------------------------- #
def test_duplicates_and_irrelevant_vacancies_do_not_count(db):
    skill = make_skill(db)
    original = add_vacancy(db, skill, "ТОО Первый", months_back(1))
    add_vacancy(db, skill, "ТОО Второй", months_back(1), duplicate_of=original.id)
    add_vacancy(db, skill, "ТОО Третий", months_back(1), relevant=False)
    db.commit()
    s = stability.compute_signals(db, skill, skill_type="general", today=TODAY)
    assert s.unique_employers == 1


def test_evidence_older_than_the_window_is_ignored(db):
    skill = make_skill(db)
    add_vacancy(db, skill, "ТОО Свежий", months_back(2))
    add_vacancy(db, skill, "ТОО Старый", months_back(cfg.WINDOW_MONTHS + 2))
    db.commit()
    s = stability.compute_signals(db, skill, skill_type="general", today=TODAY)
    assert s.unique_employers == 1
    assert [e.employer for e in s.evidence] == ["ТОО Свежий"]


# --------------------------------------------------------------------------- #
# Recommendation, in the order the specification gives
# --------------------------------------------------------------------------- #
def test_company_internal_goes_to_company_training_whatever_the_score():
    assert stability.recommend(100, "company_internal") == "company_training"
    assert stability.recommend(0, "company_internal") == "company_training"


def test_below_forty_is_the_watch_list():
    assert stability.recommend(39, "general") == "watch_list"
    assert stability.recommend(39, "product_specific") == "watch_list"


def test_product_specific_or_the_middle_band_is_a_short_course():
    assert stability.recommend(95, "product_specific") == "short_course"
    assert stability.recommend(40, "general") == "short_course"
    assert stability.recommend(69, "general") == "short_course"


def test_seventy_and_above_goes_into_the_syllabus():
    assert stability.recommend(70, "general") == "syllabus"
    assert stability.recommend(100, "mixed") == "syllabus"


# --------------------------------------------------------------------------- #
# Splitting
# --------------------------------------------------------------------------- #
def test_a_quote_that_is_not_in_the_source_marks_the_split_for_review(db, monkeypatch):
    skill = make_skill(db, key="tia_x", name="Siemens TIA Portal V18")
    add_vacancy(db, skill, "ТОО Темир", months_back(1))
    db.commit()

    from app.services.ai_schemas import SkillSplit

    def fake_ask(task, schema, **kwargs):
        return SkillSplit(stable_part="Программирование ПЛК", changing_part="TIA Portal V18",
                          skill_type="mixed", reason="выдуманная причина",
                          quote="этой строки нет ни в одном источнике"), "llm"

    monkeypatch.setattr(stability, "ask", fake_ask)
    row = stability.propose_split(db, skill, today=TODAY)
    assert row.needs_review is True
    assert row.quote_verified is False
    assert row.quote is None
    assert row.stable_part == "Программирование ПЛК"


def test_a_quote_that_stands_word_for_word_is_kept(db, monkeypatch):
    skill = make_skill(db, key="tia_y", name="Siemens TIA Portal V18")
    v = add_vacancy(db, skill, "ТОО Темир", months_back(1))
    v.raw_text = "Наши линии работают на Siemens TIA Portal V18."
    db.commit()

    from app.services.ai_schemas import SkillSplit

    monkeypatch.setattr(stability, "ask", lambda *a, **k: (SkillSplit(
        stable_part="Программирование ПЛК", changing_part="TIA Portal V18",
        skill_type="mixed", reason="r",
        quote="Наши линии работают на Siemens TIA Portal V18."), "llm"))
    row = stability.propose_split(db, skill, today=TODAY)
    assert row.quote_verified is True
    assert row.needs_review is False


def test_the_rule_based_split_keeps_the_general_part(db):
    split = stability.rule_based_split("Программирование ПЛК в TIA Portal V18")
    assert split.skill_type == "mixed"
    assert "tia portal" in (split.changing_part or "")
    assert "плк" in split.stable_part


# --------------------------------------------------------------------------- #
# The methodist decides
# --------------------------------------------------------------------------- #
def test_a_correction_changes_the_type_and_the_score(client, db):
    skill = make_skill(db, key="corrigible", name="Навык для исправления")
    for i in range(5):
        add_vacancy(db, skill, f"ТОО Компания {i}", months_back(i + 1))
    db.commit()

    before = client.post(f"/api/stability/recalculate").json()
    mine = next(i for i in before["items"] if i["skill"]["key"] == "corrigible")
    assert mine["signals"]["skill_type"] == "general"
    assert mine["points"]["generality"] == 20

    after = client.post(f"/api/stability/{skill.id}/classification", json={
        "stable_part": "Основы", "changing_part": "Конкретный продукт",
        "skill_type": "product_specific", "reason": "Это продукт, а не навык",
    }).json()
    assert after["points"]["generality"] == 0
    assert after["total"] == mine["total"] - 20
    assert after["recommendation"] == "short_course"
    assert after["classification"]["methodist_override"] is True


def test_a_correction_is_not_overwritten_by_the_next_run(db):
    skill = make_skill(db, key="kept", name="Навык методиста")
    db.commit()
    db.add(SkillClassification(skill_id=skill.id, stable_part="Моё",
                               skill_type="company_internal", methodist_override=True))
    db.commit()
    row = stability.propose_split(db, skill, today=TODAY)
    assert row.stable_part == "Моё"
    assert row.skill_type == "company_internal"


def test_a_decision_against_the_suggestion_needs_a_reason(client, db):
    skill = make_skill(db, key="decided", name="Навык для решения")
    add_vacancy(db, skill, "ТОО Один", months_back(1))
    db.commit()
    client.post("/api/stability/recalculate")

    refused = client.post(f"/api/stability/{skill.id}/decision",
                          json={"decision": "syllabus"})
    assert refused.status_code == 400

    accepted = client.post(f"/api/stability/{skill.id}/decision",
                           json={"decision": "syllabus", "reason": "Решение методиста"})
    assert accepted.status_code == 200
    assert accepted.json()["decision"] == "syllabus"
    assert accepted.json()["override_reason"] == "Решение методиста"


def test_agreeing_with_the_suggestion_needs_no_reason(client, db):
    skill = make_skill(db, key="agreed", name="Навык для согласия")
    db.commit()
    client.post("/api/stability/recalculate")
    row = client.get(f"/api/stability/{skill.id}").json()
    res = client.post(f"/api/stability/{skill.id}/decision",
                      json={"decision": row["recommendation"]})
    assert res.status_code == 200


def test_the_company_request_form_records_the_future_need(client):
    res = client.post("/api/company-requests", json={
        "company": "ТОО «Новая»", "position": "Инженер",
        "date": "2026-12-01", "text": "Нужна диагностика ПЛК.",
        "future_need": "yes",
    })
    assert res.status_code == 200
    body = res.json()
    assert body["future_need"] == "yes"
    assert any(s["skill"] and s["skill"]["key"] == "plc_diagnostics" for s in body["skills"])
