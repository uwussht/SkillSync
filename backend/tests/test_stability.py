# -*- coding: utf-8 -*-
"""Stability score: the arithmetic, the window, and who decides.

Every number here is produced in code. The LLM only splits a skill.
"""
from __future__ import annotations

import datetime as dt

import pytest

from app.ai import scoring as ai_scoring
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


def test_a_changing_skill_is_a_short_course():
    """The specification's table routes by what the skill is, not by a score band.

    A general skill scoring 40-69 used to become a short course, which is a fifth
    category the table does not have. A course is now reserved for the "Changing"
    row: a skill tied to a product or a release, which is what a course can be
    rewritten for.
    """
    assert stability.recommend(95, "product_specific") == "short_course"
    assert stability.recommend(100, "mixed") == "short_course"


def test_a_stable_skill_goes_into_the_syllabus():
    assert stability.recommend(70, "general") == "syllabus"
    assert stability.recommend(40, "general") == "syllabus"


def test_an_unclear_skill_is_only_watched():
    assert stability.recommend(80, "unclear") == "watch_list"
    assert stability.recommend(39, "general") == "watch_list"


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
    # The split now comes from app/ai/data/products.json, the same dictionary the
    # vacancy pipeline uses, so both halves keep the wording a person would write:
    # "TIA Portal V18", not the lowercased "tia portal v 18" the first draft of this
    # function produced. The assertions ignore case for that reason.
    split = stability.rule_based_split("Программирование ПЛК в TIA Portal V18")
    assert split.skill_type == "mixed"
    assert "tia portal" in (split.changing_part or "").lower()
    assert "плк" in split.stable_part.lower()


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


# --------------------------------------------------------------------------- #
# One implementation
# --------------------------------------------------------------------------- #
def test_the_database_and_the_ai_layer_give_the_same_number(db):
    """The whole point of the reconciliation, asserted on one shared example.

    This module scores from the database; `app/ai/scoring.py` scores from the
    sample schemas the CLI and the pipelines use. Both call the same four signal
    functions, so the same evidence must produce the same breakdown - otherwise
    the review screen and the CLI would argue in front of the methodist.
    """
    from app.ai.scoring import (
        demand_points, future_points, generality_points, persistence_points,
        recommend, stability_total,
    )
    from app.ai.schemas import SkillKind

    skill = make_skill(db, key="same_number", name="Диагностика ПЛК")
    for m in range(4):                                   # 4 employers, 4 months
        add_vacancy(db, skill, f"ТОО Компания {m}", months_back(m + 1))
    add_request(db, skill, "ТОО Обещали", months_back(1), future_need="yes")
    db.commit()

    s = stability.compute_signals(db, skill, skill_type="general", today=TODAY)

    # The same evidence, counted by hand against the AI layer's own functions.
    assert s.demand_points == demand_points(s.unique_employers)
    assert s.persistence_points == persistence_points(
        s.distinct_months, enough_history=s.enough_history)
    assert s.future_points == future_points(s.future_companies)
    assert s.generality_points == generality_points(SkillKind.GENERAL)
    assert s.total == stability_total(s.demand_points, s.persistence_points,
                                      s.future_points, s.generality_points)
    assert s.recommendation == recommend(s.total, SkillKind.GENERAL).api_value


def test_the_weights_are_not_defined_twice(db):
    """app/services/stability_config.py re-exports; it never holds its own number."""
    import inspect

    from app.services import stability_config as config_module

    source = inspect.getsource(config_module)
    assert "_s." in source
    # Every weight traces back to the AI layer, so a change there changes both.
    assert cfg.DEMAND_MAX == ai_scoring.DEMAND_MAX
    assert cfg.PERSISTENCE_MAX == ai_scoring.PERSISTENCE_MAX
    assert cfg.FUTURE_MAX == ai_scoring.FUTURE_MAX
    assert cfg.GENERALITY_MAX == ai_scoring.GENERALITY_MAX
    assert cfg.WATCH_LIST_BELOW == ai_scoring.WATCH_LIST_BELOW
    assert cfg.SYLLABUS_FROM == ai_scoring.SYLLABUS_FROM


def test_the_split_reads_the_skill_s_own_quote_not_the_whole_advert(db, seeded):
    """One advert's product must not be pinned on every skill that advert lists.

    The split first ran on the skill's dictionary label, so the database found a
    product on no skill at all and recommended no short courses while the CLI
    recommended two. Reading the advert instead swung it the other way: an advert
    mentioning TIA Portal V18 anywhere gave that product to electrical drawings,
    industrial safety and everything else it listed. It is the skill's own verified
    quote that carries the right wording.
    """
    import collections

    from app.models import Skill, SkillClassification
    from app.services.stability import recalculate

    recalculate(db)
    db.flush()

    products = {
        db.get(Skill, row.skill_id).key: row.changing_part
        for row in db.query(SkillClassification).all() if row.changing_part
    }
    assert products.get("plc_programming") == "TIA Portal V18"
    assert products.get("scada") == "WinCC"
    # Skills that merely appear in the same adverts must stay general.
    for key in ("electrical_drawings", "hse_industrial_safety", "hmi",
                "sensors_actuators", "instrumentation_calibration"):
        assert key not in products, (key, products.get(key))

    counts = collections.Counter(products.values())
    assert counts["TIA Portal V18"] == 1, products


def test_both_sides_route_the_same_skills_the_same_way(db, seeded):
    """The screen and the CLI must not disagree about where a skill goes."""
    from app.ai.demo import SAMPLE_TODAY
    from app.ai.fixtures import (
        load_sample_courses, load_sample_mentor_reviews, load_sample_requests,
        load_sample_syllabus, load_sample_vacancies, sample_region,
    )
    from app.ai.pipelines.gaps import analyze_gaps
    from app.ai.pipelines.mentors import analyze_mentor_reviews
    from app.ai.pipelines.requests import analyze_requests
    from app.ai.pipelines.routing import decide_all
    from app.ai.pipelines.vacancies import analyze_vacancies
    from app.models import Skill, StabilityScore
    from app.services.stability import recalculate

    recalculate(db)
    db.flush()
    from_db = {
        db.get(Skill, row.skill_id).key: row.recommendation
        for row in db.query(StabilityScore).all()
    }

    vacancies = analyze_vacancies(load_sample_vacancies(),
                                  region=sample_region()).data["vacancies"]
    requests = analyze_requests(load_sample_requests()).data["requests"]
    gaps = analyze_gaps(load_sample_syllabus(), vacancies,
                        analyze_mentor_reviews(load_sample_mentor_reviews()),
                        requests=requests, today=SAMPLE_TODAY)
    decisions = decide_all(gaps, vacancies, requests=requests,
                           courses=load_sample_courses(), today=SAMPLE_TODAY)

    for decision in decisions:
        key = decision.gap.skill_key
        if key not in from_db:
            continue
        assert from_db[key] == decision.route.api_value, key


def test_one_employer_is_unclear_however_well_it_scores(db, seeded):
    """A skill one company asked for is a watch-list item, not a syllabus change.

    Generality 20 and future need 25 clear the watch-list threshold between them,
    so a general skill with a single employer behind it scored its way into the
    syllabus on this side while the AI layer called it unclear. The number of
    employers is what makes a skill unclear, and it has to reach `recommend`.
    """
    from app.services.stability import recommend

    assert recommend(45, "general", employers=1) == "watch_list"
    assert recommend(45, "general", employers=5) == "syllabus"
    # Too little history to judge is the same kind of not-knowing.
    assert recommend(45, "general", employers=5, enough_history=False) == "watch_list"
