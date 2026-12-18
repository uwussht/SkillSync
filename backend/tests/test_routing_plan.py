# -*- coding: utf-8 -*-
"""Type -> route -> what to do about it.

The methodist's table is the specification:

    stable            -> the syllabus (the study plan already drafted)
    changing          -> a short course (from the delivered catalogue)
    company-specific  -> training at that company
    unclear           -> the watch list, with what is missing named

These tests check the step after the score: that each type produces the one
action it should, that the courses come from the real workbook and are matched
in code, and that the methodist's own decision outranks the suggestion.
"""
from __future__ import annotations

import datetime as dt

import pytest

from app.models import Skill, SkillClassification, StabilityScore
from app.services import course_catalog as cc
from app.services import routing_plan
from app.services.text import employer_key

TODAY = dt.date(2026, 12, 17)


# --------------------------------------------------------------------------- #
# The catalogue itself
# --------------------------------------------------------------------------- #
def test_catalog_loads_the_delivered_workbook():
    catalog = cc.load_catalog()
    assert catalog.count == 204
    assert catalog.source_file.endswith(".xlsx")
    assert "Автоматизация и управление" in catalog.tracks


def test_a_missing_catalog_is_not_an_error(tmp_path):
    catalog = cc.load_catalog(str(tmp_path / "nothing.json"))
    assert catalog.count == 0
    assert cc.match_courses(cc.SkillTerms(core=["plc"]), catalog=catalog) == []


def test_the_product_is_found_without_its_release():
    """The catalogue teaches "TIA Portal"; the advert asked for "TIA Portal V18".

    Dropping the match there would hide the courses that are actually about the
    product, so the base name counts and the release is named as missing - the
    same judgement `pipelines/courses.py` makes about a course on the wrong
    version.
    """
    terms = cc.SkillTerms(
        core=["Программирование ПЛК", "plc programming", "ladder logic"],
        product=["TIA Portal V18"],
        level="middle",
    )
    matches = cc.match_courses(terms)
    named = [m for m in matches if "TIA Portal" in m.matched]
    assert named, "the catalogue has TIA Portal courses"
    assert all("TIA Portal V18" in m.missing for m in matches)


def test_naming_the_release_beats_naming_the_product(tmp_path):
    """Two otherwise identical courses: the one on the right release wins."""
    import json

    (tmp_path / "c.json").write_text(json.dumps({"courses": [
        {"id": "a", "title": "TIA Portal: базовый курс", "track": "t",
         "skills": [], "level": "Intermediate"},
        {"id": "b", "title": "TIA Portal V18: базовый курс", "track": "t",
         "skills": [], "level": "Intermediate"},
    ]}), encoding="utf-8")
    catalog = cc.load_catalog(str(tmp_path / "c.json"))
    matches = cc.match_courses(cc.SkillTerms(product=["TIA Portal V18"],
                                             level="middle"), catalog=catalog)
    assert [m.course.id for m in matches] == ["b", "a"]


def test_every_match_says_what_it_matched_on():
    matches = cc.match_courses(cc.SkillTerms(core=["SCADA"], level="middle"))
    assert matches
    assert all(m.matched for m in matches)
    assert all(m.score >= cc.MIN_SCORE for m in matches)


def test_the_order_is_stable_between_runs():
    terms = cc.SkillTerms(core=["SCADA"], level="middle")
    first = [m.course.id for m in cc.match_courses(terms)]
    second = [m.course.id for m in cc.match_courses(terms)]
    assert first == second


def test_an_unknown_skill_matches_nothing():
    terms = cc.SkillTerms(core=["ҚЫЗЫЛҚҰМ ішкі регламенті 42"], level="middle")
    assert cc.match_courses(terms) == []


# --------------------------------------------------------------------------- #
# The four routes
# --------------------------------------------------------------------------- #
def _skill(db, key, name, *, aliases=None, category="automation"):
    skill = Skill(key=key, name_en=name, name_ru=name, name_kk=name,
                  aliases=aliases or [name], category=category, is_sample=False)
    db.add(skill)
    db.flush()
    return skill


def _classify(db, skill, *, stable, changing, kind):
    db.add(SkillClassification(skill_id=skill.id, stable_part=stable,
                               changing_part=changing, skill_type=kind,
                               source="demo"))
    db.flush()


def _score(db, skill, *, total, route, skill_type, employers=5, months=6,
           decision=None):
    row = StabilityScore(skill_id=skill.id, total=total, recommendation=route,
                         skill_type=skill_type, unique_employers=employers,
                         distinct_months=months, history_months=months,
                         enough_history=months >= 3, future_companies=1,
                         decision=decision)
    db.add(row)
    db.flush()
    return row


def test_a_changing_skill_gets_courses_from_the_catalogue(db):
    skill = _skill(db, "plc_programming_x", "Программирование ПЛК",
                   aliases=["plc programming", "ladder logic", "tia portal"])
    _classify(db, skill, stable="Программирование ПЛК",
              changing="TIA Portal V18", kind="mixed")
    _score(db, skill, total=62, route="short_course", skill_type="mixed")

    plan = routing_plan.plan_for_skill(db, skill, today=TODAY)
    action = plan["action"]
    assert plan["route"] == "short_course"
    assert action["kind"] == "courses"
    assert action["courses"], "the catalogue has PLC courses"
    assert action["catalog"]["count"] == 204
    assert action["next_step_key"] == "plan.next_pick_course"
    assert action["build_new"] is None


def test_nothing_in_the_catalogue_means_write_one(db):
    skill = _skill(db, "internal_tool_x", "ҚЫЗЫЛҚҰМ ішкі регламенті 42",
                   aliases=["ҚЫЗЫЛҚҰМ ішкі регламенті 42"])
    _classify(db, skill, stable="ҚЫЗЫЛҚҰМ ішкі регламенті 42",
              changing="нұсқа 42", kind="product_specific")
    _score(db, skill, total=55, route="short_course", skill_type="product_specific")

    action = routing_plan.plan_for_skill(db, skill, today=TODAY)["action"]
    assert action["courses"] == []
    assert action["build_new"]["hours"] > 0
    assert action["next_step_key"] == "plan.next_build_course"


def test_a_stable_skill_points_at_the_study_plan(db, analyzed):
    skill = db.query(Skill).filter(Skill.key == "plc_diagnostics").one()
    _classify(db, skill, stable="Диагностика ПЛК", changing=None, kind="general")
    _score(db, skill, total=100, route="syllabus", skill_type="general")

    plan = routing_plan.plan_for_skill(db, skill, syllabus=analyzed, today=TODAY)
    action = plan["action"]
    assert action["kind"] == "study_plan"
    assert action["gap_id"] is not None
    assert action["topic_title"]
    assert action["hours"]["total"] > 0
    # The change proposal the methodist approves on step 6, not a second one.
    assert action["proposal"] is None or action["proposal"]["id"] > 0
    assert "courses" not in action


def test_a_company_system_names_the_company(db):
    from app.models import Vacancy

    skill = _skill(db, "internal_reporting_x", "Внутренняя система отчётности")
    db.add(Vacancy(title="Инженер", employer="ТОО «Атырау НПЗ Сервис»",
                   employer_key=employer_key("ТОО «Атырау НПЗ Сервис»"),
                   region="Атырау", date_posted=TODAY - dt.timedelta(days=20),
                   raw_text="Внутренняя система отчётности", relevant=True,
                   is_sample=False))
    db.flush()
    _classify(db, skill, stable="Внутренняя система отчётности", changing=None,
              kind="company_internal")
    _score(db, skill, total=10, route="company_training",
           skill_type="company_internal", employers=1)

    action = routing_plan.plan_for_skill(db, skill, today=TODAY)["action"]
    assert action["kind"] == "company_training"
    assert [c["name"] for c in action["companies"]] == ["ТОО «Атырау НПЗ Сервис»"]
    assert action["next_step_key"] == "plan.next_company_training"


def test_an_unclear_skill_says_what_is_missing(db):
    skill = _skill(db, "new_skill_x", "Новый навык из одной вакансии")
    _score(db, skill, total=20, route="watch_list", skill_type="general",
           employers=1, months=1)

    action = routing_plan.plan_for_skill(db, skill, today=TODAY)["action"]
    assert action["kind"] == "watch"
    keys = [m["key"] for m in action["missing"]]
    assert "plan.missing_employers" in keys
    assert action["recheck_after"] == (
        TODAY + dt.timedelta(days=routing_plan.RECHECK_DAYS)
    ).isoformat()


def test_the_methodist_decision_outranks_the_suggestion(db):
    skill = _skill(db, "plc_programming_y", "Программирование ПЛК",
                   aliases=["plc programming", "ladder logic"])
    _classify(db, skill, stable="Программирование ПЛК",
              changing="TIA Portal V18", kind="mixed")
    _score(db, skill, total=80, route="syllabus", skill_type="general",
           decision="short_course")

    plan = routing_plan.plan_for_skill(db, skill, today=TODAY)
    assert plan["recommendation"] == "syllabus"
    assert plan["route"] == "short_course"
    assert plan["action"]["kind"] == "courses"
    assert plan["decided"] is True


# --------------------------------------------------------------------------- #
# Through the API
# --------------------------------------------------------------------------- #
def test_plans_endpoint_groups_act_first_watch_last(client):
    assert client.post("/api/stability/recalculate?lang=ru", json={}).status_code == 200
    body = client.get("/api/stability/plans?lang=ru").json()
    assert body["items"]
    assert set(body["counts"]) == {"syllabus", "short_course", "company_training",
                                   "watch_list"}
    order = {"syllabus": 0, "short_course": 1, "company_training": 2, "watch_list": 3}
    positions = [order[i["route"]] for i in body["items"]]
    assert positions == sorted(positions)
    for item in body["items"]:
        assert item["action"]["kind"] == routing_plan.ACTION_FOR_ROUTE[item["route"]]


def test_one_skill_plan_endpoint(client):
    client.post("/api/stability/recalculate?lang=ru", json={})
    first = client.get("/api/stability/plans?lang=ru").json()["items"][0]
    one = client.get(f"/api/stability/{first['skill']['id']}/plan?lang=ru").json()
    assert one["skill"]["id"] == first["skill"]["id"]
    assert one["route"] == first["route"]


def test_courses_endpoint_serves_the_catalogue(client):
    body = client.get("/api/courses?q=SCADA&limit=3").json()
    assert body["count"] == 204
    assert 1 <= len(body["items"]) <= 3
    assert all(item["url"] for item in body["items"])


def test_every_plan_key_exists_in_every_language(client):
    """A screen that falls back to a raw key is a screen nobody can read."""
    keys = set()
    client.post("/api/stability/recalculate?lang=ru", json={})
    for item in client.get("/api/stability/plans?lang=ru").json()["items"]:
        keys.add(item["why_key"])
        keys.add(item["action"]["headline_key"])
        keys.add(item["action"]["next_step_key"])
        for missing in item["action"].get("missing", []):
            keys.add(missing["key"])
    assert keys
    for lang in ("ru", "kk", "en"):
        dictionary = client.get(f"/api/i18n/{lang}").json()
        for key in keys:
            group, name = key.split(".")
            assert name in dictionary[group], f"{key} missing in {lang}"


@pytest.mark.parametrize("skill_type", ["general", "mixed", "product_specific",
                                        "company_internal", "unclear"])
def test_every_type_is_named_in_every_language(client, skill_type):
    for lang in ("ru", "kk", "en"):
        assert skill_type in client.get(f"/api/i18n/{lang}").json()["stability"]


def test_the_methodist_can_set_unclear(client):
    """The specification's fourth type is a type, not only a verdict."""
    client.post("/api/stability/recalculate?lang=ru", json={})
    skill_id = client.get("/api/stability/plans?lang=ru").json()["items"][0]["skill"]["id"]
    body = client.post(
        f"/api/stability/{skill_id}/classification?lang=ru",
        json={"stable_part": "x", "changing_part": None, "skill_type": "unclear"},
    )
    assert body.status_code == 200, body.text
    row = body.json()
    assert row["signals"]["skill_type"] == "unclear"
    assert row["recommendation"] == "watch_list"
    plan = client.get(f"/api/stability/{skill_id}/plan?lang=ru").json()
    assert plan["action"]["kind"] == "watch"
