# -*- coding: utf-8 -*-
"""Employer-test readiness, before and after changes."""
import pytest

from app.models import ChangeProposal, EmployerTest, Skill, SkillGap, TestTask
from app.services.employer_tests import readiness_report, split_tasks
from app.services.scoring import test_readiness as compute_readiness


class _T:
    """Minimal stand-in for a TestTask."""
    def __init__(self, id, points, status):
        self.id, self.points, self.status = id, points, status


def test_weights_are_full_half_zero():
    tasks = [_T(1, 10, "covered"), _T(2, 10, "partly"), _T(3, 10, "not_covered")]
    r = compute_readiness(tasks)
    assert r.earned == 15.0 and r.total == 30.0
    assert r.score == 50.0
    assert (r.covered, r.partly, r.not_covered) == (1, 1, 1)
    assert r.equal_weights is False


def test_equal_weights_when_no_points_given():
    tasks = [_T(1, None, "covered"), _T(2, None, "not_covered"),
             _T(3, None, "not_covered"), _T(4, None, "covered")]
    r = compute_readiness(tasks)
    assert r.equal_weights is True
    assert r.total == 4.0 and r.earned == 2.0 and r.score == 50.0


def test_points_weight_the_score():
    """A heavy task matters more than a light one."""
    heavy = compute_readiness([_T(1, 90, "covered"), _T(2, 10, "not_covered")])
    light = compute_readiness([_T(1, 10, "covered"), _T(2, 90, "not_covered")])
    assert heavy.score == 90.0
    assert light.score == 10.0


def test_empty_test_is_zero():
    r = compute_readiness([])
    assert r.score == 0.0 and r.total == 0.0


def test_unknown_status_counts_as_not_covered():
    r = compute_readiness([_T(1, 10, "weird")])
    assert r.score == 0.0 and r.not_covered == 1


def test_sample_test_readiness(seeded, db):
    test = db.query(EmployerTest).first()
    r = compute_readiness(test.tasks)
    assert r.total == 115.0                 # points in the sample test
    assert 0 < r.score < 100
    manual = sum(
        (t.points or 0) * {"covered": 1.0, "partly": 0.5, "not_covered": 0.0}[t.status]
        for t in test.tasks
    )
    assert r.earned == pytest.approx(manual)


def test_readiness_rises_after_accepting_the_plc_change(analyzed, db):
    test = db.query(EmployerTest).first()
    syllabus = analyzed
    report_before = readiness_report(db, test, syllabus)
    assert report_before["before"] == report_before["after"]   # nothing accepted yet

    skill = db.query(Skill).filter(Skill.key == "plc_diagnostics").one()
    gap = db.query(SkillGap).filter(
        SkillGap.syllabus_id == syllabus.id, SkillGap.skill_id == skill.id
    ).one()
    proposal = db.query(ChangeProposal).filter(
        ChangeProposal.gap_id == gap.id).first()
    proposal.status = "accepted"
    db.flush()

    report = readiness_report(db, test, syllabus)
    assert report["after"]["score"] > report["before"]["score"]
    assert report["tasks_projected_covered"] >= 4      # 5 PLC-diagnostics tasks
    assert report["disclaimer_key"] == "tests.readiness_disclaimer"
    proposal.status = "pending"
    db.flush()


def test_methodist_override_changes_readiness(seeded, db):
    test = db.query(EmployerTest).first()
    task = next(t for t in test.tasks if t.status == "not_covered")
    before = compute_readiness(test.tasks).score
    task.status = "covered"
    task.status_overridden = True
    db.flush()
    assert compute_readiness(test.tasks).score > before
    task.status = "not_covered"
    task.status_overridden = False
    db.flush()


def test_overridden_status_survives_reanalysis(analyzed, db):
    from app.services.employer_tests import analyze_test
    test = db.query(EmployerTest).first()
    task = next(t for t in test.tasks if t.status == "not_covered")
    task.status = "partly"
    task.status_overridden = True
    db.commit()
    analyze_test(db, test, analyzed)
    db.refresh(task)
    assert task.status == "partly"
    task.status = "not_covered"
    task.status_overridden = False
    db.commit()


def test_task_splitting_reads_numbers_and_points():
    raw = (
        "1. Прочитайте схему щита управления. (5 баллов)\n"
        "2. Опишите порядок LOTO\n"
        "   и перечислите средства защиты. (10 баллов)\n"
        "3. Настройте обмен Modbus RTU.\n"
    )
    tasks = split_tasks(raw)
    assert [t["number"] for t in tasks] == [1, 2, 3]
    assert tasks[0]["points"] == 5.0
    assert tasks[1]["points"] == 10.0
    assert "средства защиты" in tasks[1]["text"]
    assert tasks[2]["points"] is None


def test_task_lines_may_carry_a_label_word():
    """"Задание 1." / "Task 1:" / "Тапсырма 1." are as common as a bare "1.»."""
    from app.services.employer_tests import split_tasks

    ru = split_tasks("Задание 1. Настроить ПЛК. (5 баллов)\nЗадание 2. Диагностика. (10 баллов)")
    assert [t["number"] for t in ru] == [1, 2]
    assert [t["points"] for t in ru] == [5.0, 10.0]
    assert ru[0]["text"] == "Настроить ПЛК."

    assert len(split_tasks("Task 1: Configure the VFD (5 points)")) == 1
    assert len(split_tasks("Тапсырма 1. ПЛК баптау (5 ұпай)")) == 1
    assert len(split_tasks("1. Собрать схему (4 балла)")) == 1


def test_a_continuation_line_starting_with_a_number_does_not_open_a_task():
    from app.services.employer_tests import split_tasks

    tasks = split_tasks("1. Собрать схему\n   и подать питание 220 В\n2. Проверить")
    assert len(tasks) == 2
    assert "220 В" in tasks[0]["text"]
