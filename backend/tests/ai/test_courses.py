# -*- coding: utf-8 -*-
"""Short courses: reuse what exists, build only what must be built."""
from datetime import date

import pytest

from app.ai.fixtures import load_sample_courses
from app.ai.normalize.products import split_skill
from app.ai.pipelines.courses import (
    FRESH_DAYS, build_course, build_practical_test, match_courses, recommend_course,
)
from app.ai.pipelines.inclusivity import protected_attributes_in
from app.ai.schemas import ExistingCourse, Lang, Level

TODAY = date(2026, 6, 1)
TIA = "Siemens TIA Portal V18"


@pytest.fixture
def courses():
    return load_sample_courses()


class TestMatchingWhatExists:
    def test_the_closest_course_comes_first(self, courses):
        matches = match_courses(courses, split_skill(TIA), today=TODAY)
        assert matches[0].course.id == "c01"          # the TIA Portal V15 course

    def test_it_says_what_the_closest_course_covers_and_misses(self, courses):
        best = match_courses(courses, split_skill(TIA), today=TODAY)[0]
        assert best.covers and best.missing
        assert any("верси" in m or "release" in m for m in best.missing)

    def test_a_course_for_the_wrong_release_is_not_good_enough(self, courses):
        best = match_courses(courses, split_skill(TIA), today=TODAY)[0]
        assert not best.good_enough

    def test_a_current_course_for_the_same_product_is_good_enough(self, courses):
        fresh = ExistingCourse(id="cX", title="Работа в TIA Portal V18",
                               hours=24, level=Level.MIDDLE,
                               skills=["plc_programming"], updated_at=TODAY)
        best = match_courses([fresh] + courses, split_skill(TIA), today=TODAY)[0]
        assert best.course.id == "cX" and best.good_enough

    def test_a_stale_course_is_flagged_as_stale(self, courses):
        old = ExistingCourse(id="cOld", title="Работа в TIA Portal V18",
                             skills=["plc_programming"], level=Level.MIDDLE,
                             updated_at=date(2026, 6, 1).replace(year=2020))
        match = match_courses([old], split_skill(TIA), today=TODAY)[0]
        assert any("обновлялся" in m for m in match.missing)
        assert not match.good_enough

    def test_an_unrelated_course_scores_low(self, courses):
        matches = match_courses(courses, split_skill(TIA), today=TODAY)
        assert matches[-1].score < 50


class TestBuildingOne:
    def test_the_course_is_about_the_changing_part(self):
        outline = build_course(split_skill(TIA), today=TODAY)
        assert "TIA Portal V18" in outline.title
        assert outline.skill_key == "plc_programming"

    def test_the_session_hours_add_up_to_the_total(self):
        outline = build_course(split_skill(TIA), today=TODAY)
        assert outline.hours_total == pytest.approx(sum(s.hours for s in outline.sessions))
        assert all(
            s.hours == pytest.approx(s.theory_hours + s.practice_hours)
            for s in outline.sessions
        )

    def test_it_is_mostly_practice(self):
        outline = build_course(split_skill(TIA), today=TODAY)
        practice = sum(s.practice_hours for s in outline.sessions)
        assert practice > outline.hours_total / 2

    def test_longer_at_a_higher_level(self):
        junior = build_course(split_skill(TIA), level=Level.BEGINNER, today=TODAY)
        senior = build_course(split_skill(TIA), level=Level.SENIOR, today=TODAY)
        assert senior.hours_total > junior.hours_total

    def test_the_stable_core_is_a_prerequisite_not_part_of_the_course(self):
        outline = build_course(split_skill(TIA), today=TODAY)
        assert outline.prerequisites
        assert "Программирование ПЛК" in outline.prerequisites[0]

    def test_it_carries_the_date_it_must_be_re_checked(self):
        outline = build_course(split_skill(TIA), today=TODAY)
        assert outline.review_after == "2027-06-01"

    def test_building_one_for_a_general_skill_warns(self):
        outline = build_course(split_skill("диагностика ПЛК"), today=TODAY)
        assert any(w.code == "course_for_general_skill" for w in outline.warnings)

    def test_it_is_written_in_the_requested_language(self):
        for lang, word in [(Lang.EN, "short course"), (Lang.KK, "қысқа курс")]:
            outline = build_course(split_skill(TIA), lang=lang, today=TODAY)
            assert word in outline.title

    def test_no_protected_attribute_appears_anywhere_in_it(self):
        for lang in Lang:
            outline = build_course(split_skill(TIA), lang=lang, today=TODAY)
            text = " ".join(
                [outline.title, outline.subtitle, outline.assessment, outline.rationale]
                + [s.title + s.outcome for s in outline.sessions]
                + [t.text for t in outline.practical_test.tasks]
            )
            assert protected_attributes_in(text) == []


class TestThePracticalTest:
    def test_the_tasks_are_newly_written_for_the_course(self):
        test = build_practical_test(split_skill(TIA))
        assert test.tasks and all("TIA Portal V18" in t.text for t in test.tasks)
        assert test.disclaimer

    def test_every_task_carries_a_rubric(self):
        test = build_practical_test(split_skill(TIA))
        assert all(t.rubric for t in test.tasks)

    def test_the_tasks_differ_from_each_other(self):
        test = build_practical_test(split_skill(TIA))
        assert len({t.text for t in test.tasks}) == len(test.tasks)


class TestTheRecommendation:
    def test_it_proposes_updating_the_close_course_rather_than_writing_one(self, courses):
        rec = recommend_course(split_skill(TIA), courses, today=TODAY)
        assert "обновить" in rec.recommendation

    def test_it_still_hands_over_an_outline_when_nothing_is_good_enough(self, courses):
        rec = recommend_course(split_skill(TIA), courses, today=TODAY)
        assert rec.build_new is not None

    def test_it_builds_nothing_when_a_course_already_fits(self, courses):
        fresh = ExistingCourse(id="cX", title="Работа в TIA Portal V18",
                               skills=["plc_programming"], level=Level.MIDDLE,
                               updated_at=TODAY)
        rec = recommend_course(split_skill(TIA), [fresh] + courses, today=TODAY)
        assert rec.build_new is None
        assert "использовать" in rec.recommendation

    def test_the_comparison_is_always_shown(self, courses):
        rec = recommend_course(split_skill(TIA), courses, today=TODAY)
        assert len(rec.matches) == len(courses)

    def test_with_no_catalogue_at_all_it_builds(self):
        rec = recommend_course(split_skill(TIA), [], today=TODAY)
        assert rec.build_new is not None and rec.matches == []

    def test_freshness_is_measured_in_days_not_guessed(self):
        assert FRESH_DAYS == 730
