# -*- coding: utf-8 -*-
"""Hours balance, level detection and level warnings."""
from app.models import ChangeProposal, Module, Skill, SkillGap, Topic
from app.services.levels import detect_level, hours_balance, level_warnings
from app.services.scoring import counted_vacancies


def test_balance_suggests_what_to_shorten(analyzed, db):
    module = next(m for m in analyzed.modules if m.code == "M3")
    balance = hours_balance(db, analyzed, module_id=module.id, added_hours=24)
    assert balance["needs_balancing"] is True
    assert balance["projected_hours"] == module.total_hours + 24
    assert balance["candidates"], "must propose topics to shorten"
    assert balance["enough_to_balance"] is True
    # the reduction is spread, not taken out of a single topic
    assert len(balance["candidates"]) > 1
    assert sum(c["can_reduce_by"] for c in balance["candidates"]) == 24
    for c in balance["candidates"]:
        assert c["can_reduce_by"] <= c["current_hours"] // 3   # at most a third
        assert c["hours_after"] >= 8                           # never gutted
        assert c["hours_after"] == c["current_hours"] - c["can_reduce_by"]


def test_locked_topics_are_never_proposed_for_cutting(analyzed, db):
    module = next(m for m in analyzed.modules if m.code == "M3")
    locked = module.topics[0]
    locked.locked = True
    db.flush()
    balance = hours_balance(db, analyzed, module_id=module.id, added_hours=24)
    ids = [c["topic_id"] for c in balance["candidates"]]
    assert locked.id not in ids
    assert any(t["topic_id"] == locked.id for t in balance["locked_topics_excluded"])
    locked.locked = False
    db.flush()


def test_no_balancing_needed_when_nothing_is_added(analyzed, db):
    module = analyzed.modules[0]
    assert hours_balance(db, analyzed, module_id=module.id,
                         added_hours=0)["needs_balancing"] is False


def test_level_detection_uses_employer_demand(analyzed, db):
    skill = db.query(Skill).filter(Skill.key == "plc_diagnostics").one()
    demand = detect_level(db, skill, counted_vacancies(db))
    assert set(demand.counts) == {"Beginner", "Middle", "Senior"}
    assert demand.recommended in ("Beginner", "Middle", "Senior")
    assert demand.counts["Middle"] >= demand.counts["Beginner"]
    assert sum(demand.employers_per_level.values()) >= 5


def test_warning_when_hours_are_too_low_for_the_level():
    w = level_warnings(level="Middle", added_hours=4, module=None,
                       prerequisite_skills=[], taught_skills=set())
    codes = [x["code"] for x in w]
    assert "hours_too_low" in codes


def test_warning_for_missing_prerequisites():
    w = level_warnings(level="Middle", added_hours=24, module=None,
                       prerequisite_skills=["scada", "plc_programming"],
                       taught_skills={"plc_programming"})
    missing = [x for x in w if x["code"] == "missing_prerequisites"]
    assert missing and missing[0]["detail"]["missing"] == ["scada"]


def test_senior_is_flagged_as_advanced_or_elective():
    w = level_warnings(level="Senior", added_hours=40, module=None,
                       prerequisite_skills=[], taught_skills=set())
    assert any(x["code"] == "senior_should_be_elective" for x in w)


def test_all_three_levels_have_a_full_plan(analyzed, db):
    gap = db.query(SkillGap).filter(
        SkillGap.skill_id == db.query(Skill).filter(
            Skill.key == "plc_diagnostics").one().id,
        SkillGap.syllabus_id == analyzed.id,
    ).one()
    levels = gap.analysis["levels"]
    assert set(levels) == {"Beginner", "Middle", "Senior"}
    for level, plan in levels.items():
        assert plan["learning_outcome"]
        assert plan["lesson_plan"]
        assert plan["assessment_task"]
        assert plan["rubric"]
        assert plan["theory_hours"] > 0 and plan["practice_hours"] > 0
        needs = {a["need"] for a in plan["adaptations"]}
        assert needs == {"visual", "hearing", "mobility", "learning"}
        assert all(a["same_outcome"] for a in plan["adaptations"])


def test_choosing_a_level_updates_the_proposal(analyzed, client, db):
    gap = db.query(SkillGap).filter(
        SkillGap.syllabus_id == analyzed.id,
        SkillGap.skill_id == db.query(Skill).filter(
            Skill.key == "plc_diagnostics").one().id,
    ).one()
    before = db.query(ChangeProposal).filter(ChangeProposal.gap_id == gap.id).first()
    before_hours = (before.payload or {}).get("hours")

    r = client.post(f"/api/syllabi/{analyzed.id}/gaps/{gap.id}/level",
                    json={"level": "Senior"})
    assert r.status_code == 200
    assert r.json()["chosen_level"] == "Senior"
    assert r.json()["recommended_level"] == "Middle"   # AI suggestion still visible

    db.expire_all()
    after = db.query(ChangeProposal).filter(ChangeProposal.gap_id == gap.id).first()
    assert after.level == "Senior"
    assert after.payload["hours"] != before_hours
    client.post(f"/api/syllabi/{analyzed.id}/gaps/{gap.id}/level",
                json={"level": "Middle"})
