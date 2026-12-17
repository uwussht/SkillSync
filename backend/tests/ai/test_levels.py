import pytest

from app.ai.fixtures import load_sample_syllabus, load_sample_vacancies
from app.ai.pipelines import analyze_vacancies, build_level_options, level_summary
from app.ai.pipelines.levels import (
    build_lesson_plan, detect_levels, movable_hours, recommend_level,
)
from app.ai.schemas import Lang, Level, Module, SkillMention, Topic, Vacancy


@pytest.fixture(scope="module")
def world():
    syllabus = load_sample_syllabus()
    vacancies = analyze_vacancies(load_sample_vacancies()).data["vacancies"]
    return syllabus, vacancies


def vac(id, employer, level=None):
    return Vacancy(id=id, title="t", employer=employer, employer_key=employer,
                   skills=[SkillMention(raw_text="диагностика ПЛК",
                                        canonical="plc_diagnostics", level=level)])


class TestLevelDetection:
    def test_it_counts_the_levels_employers_asked_for(self):
        rows = [vac("1", "a", Level.MIDDLE), vac("2", "b", Level.MIDDLE),
                vac("3", "c", Level.SENIOR)]
        votes = detect_levels("plc_diagnostics", rows)
        assert votes[Level.MIDDLE] == 2 and votes[Level.SENIOR] == 1

    def test_the_most_requested_level_is_recommended(self):
        rows = [vac("1", "a", Level.BEGINNER), vac("2", "b", Level.BEGINNER),
                vac("3", "c", Level.SENIOR)]
        assert recommend_level("plc_diagnostics", rows)[0] is Level.BEGINNER

    def test_a_tie_prefers_the_lower_level(self):
        rows = [vac("1", "a", Level.MIDDLE), vac("2", "b", Level.SENIOR)]
        assert recommend_level("plc_diagnostics", rows)[0] is Level.MIDDLE

    def test_silence_means_middle_and_says_so(self):
        level, reason = recommend_level("plc_diagnostics", [vac("1", "a")])
        assert level is Level.MIDDLE and reason == "no_signal"

    def test_duplicates_do_not_vote(self):
        rows = [vac("1", "a", Level.SENIOR), vac("2", "a", Level.SENIOR)]
        rows[1].duplicate_of = "1"
        assert detect_levels("plc_diagnostics", rows)[Level.SENIOR] == 1


class TestLevelOptions:
    def test_the_methodist_is_offered_all_three_levels(self, world):
        plans = build_level_options("plc_diagnostics", *world)
        assert [p.level for p in plans] == [Level.BEGINNER, Level.MIDDLE, Level.SENIOR]

    def test_exactly_one_level_is_recommended(self, world):
        plans = build_level_options("plc_diagnostics", *world)
        assert sum(1 for p in plans if p.recommended) == 1

    def test_senior_is_marked_elective_and_explains_why(self, world):
        senior = build_level_options("plc_diagnostics", *world)[2]
        assert senior.is_elective
        assert any(w.code == "senior_elective" for w in senior.warnings)

    def test_each_level_has_everything_the_screen_needs(self, world):
        for plan in build_level_options("plc_diagnostics", *world):
            assert plan.outcome and plan.steps and plan.assessment_task
            assert plan.rubric and plan.adaptations
            assert plan.hours_theory > 0 and plan.hours_practice > 0

    def test_practice_grows_with_the_level(self, world):
        plans = build_level_options("plc_diagnostics", *world)
        shares = [p.hours_practice / (p.hours_theory + p.hours_practice) for p in plans]
        assert shares[0] < shares[1] < shares[2]

    def test_step_hours_add_up_to_the_declared_hours(self, world):
        for plan in build_level_options("plc_diagnostics", *world):
            total = round(sum(s.hours for s in plan.steps), 1)
            assert total == round(plan.hours_theory + plan.hours_practice, 1)

    def test_every_level_includes_an_assessment_step(self, world):
        for plan in build_level_options("plc_diagnostics", *world):
            assert any(s.kind == "assessment" for s in plan.steps)

    def test_plans_are_produced_in_each_language(self, world):
        outcomes = {
            lang: build_level_options("plc_diagnostics", *world, lang=lang)[1].outcome
            for lang in (Lang.RU, Lang.KK, Lang.EN)
        }
        assert len(set(outcomes.values())) == 3

    def test_summary_tells_the_ui_what_each_level_costs(self, world):
        summary = level_summary(build_level_options("plc_diagnostics", *world))
        assert summary["recommended"] in {"beginner", "middle", "senior"}
        assert summary["hours"]["senior"] > summary["hours"]["beginner"]


class TestWarnings:
    def small_module(self):
        return Module(id="m9", title="Маленький модуль", order=9, hours_total=10,
                      topics=[Topic(id="t1", title="Закреплённая", hours=8, locked=True),
                              Topic(id="t2", title="Обычная", hours=2)])

    def test_a_level_that_does_not_fit_the_hours_is_flagged(self, world):
        syllabus, _ = world
        plan = build_lesson_plan("plc_diagnostics", Level.SENIOR, self.small_module(),
                                 syllabus, lang=Lang.RU)
        assert any(w.code == "hours_unrealistic" for w in plan.warnings)

    def test_the_warning_names_the_hours_on_both_sides(self, world):
        syllabus, _ = world
        plan = build_lesson_plan("plc_diagnostics", Level.SENIOR, self.small_module(),
                                 syllabus, lang=Lang.RU)
        message = next(w.message for w in plan.warnings if w.code == "hours_unrealistic")
        assert "20" in message and "1" in message

    def test_a_level_that_fits_is_not_flagged(self, world):
        syllabus, vacancies = world
        plan = build_level_options("plc_diagnostics", syllabus, vacancies)[0]
        assert not any(w.code == "hours_unrealistic" for w in plan.warnings)

    def test_a_missing_prerequisite_is_flagged(self, world):
        syllabus, _ = world
        stripped = syllabus.model_copy(deep=True)
        module = next(m for m in stripped.modules if m.id == "m3")
        module.topics = [t for t in module.topics if "рограммирование" not in t.title]
        module.outcomes = []
        plan = build_lesson_plan("plc_diagnostics", Level.MIDDLE, module, stripped)
        assert any(w.code == "prerequisite_missing" for w in plan.warnings)

    def test_prerequisites_are_listed_for_the_methodist(self, world):
        plan = build_level_options("plc_diagnostics", *world)[1]
        assert "Программирование ПЛК" in plan.prerequisites

    def test_movable_hours_ignore_locked_topics(self):
        assert movable_hours(self.small_module()) == 1.0
