import pytest

from app.ai.fixtures import load_sample_syllabus, load_sample_teachers
from app.ai.pipelines import (
    assign_teacher, module_required_skills, recommend_teachers, required_level_for,
    score_teacher,
)
from app.ai.pipelines.inclusivity import protected_attributes_in
from app.ai.schemas import Lang, Level, Module, Outcome, Teacher, Topic


@pytest.fixture
def teachers():
    return load_sample_teachers()


@pytest.fixture(scope="module")
def syllabus():
    return load_sample_syllabus()


def teacher(id="x", skills=None, langs=("ru",), max_hours=600, assigned=0):
    skills = skills or {}
    return Teacher(id=id, full_name=f"Teacher {id}", skills=list(skills),
                   skill_levels=skills, languages=[Lang(l) for l in langs],
                   max_hours=max_hours, assigned_hours=assigned)


class TestSampleTeachers:
    def test_the_database_has_eight_labelled_teachers(self, teachers):
        assert len(teachers) == 8 and all(t.is_sample for t in teachers)

    def test_free_hours_are_derived_not_stored(self, teachers):
        for t in teachers:
            assert t.free_hours == t.max_hours - t.assigned_hours


class TestScoring:
    def test_all_skills_at_level_in_language_with_room_scores_full(self):
        t = teacher(skills={"scada": Level.MIDDLE, "hmi": Level.MIDDLE})
        rec = score_teacher(t, ["scada", "hmi"], required_level=Level.MIDDLE,
                            lang=Lang.RU, hours_needed=100)
        assert rec.score == 100.0

    def test_missing_skills_cost_proportionally(self):
        t = teacher(skills={"scada": Level.MIDDLE})
        rec = score_teacher(t, ["scada", "hmi"], hours_needed=10)
        assert rec.skill_fit == 20.0

    def test_a_level_below_requirement_costs_half_the_level_points(self):
        t = teacher(skills={"scada": Level.BEGINNER})
        rec = score_teacher(t, ["scada"], required_level=Level.SENIOR, hours_needed=10)
        assert rec.level_fit == 12.5

    def test_wrong_language_costs_the_language_points(self):
        t = teacher(skills={"scada": Level.MIDDLE}, langs=("kk",))
        assert score_teacher(t, ["scada"], lang=Lang.EN, hours_needed=10).language_fit == 0

    def test_hours_fit_scales_with_what_is_actually_free(self):
        t = teacher(skills={"scada": Level.MIDDLE}, max_hours=100, assigned=70)
        assert score_teacher(t, ["scada"], hours_needed=60).hours_fit == 10.0

    def test_a_full_teacher_scores_zero_on_hours(self):
        t = teacher(skills={"scada": Level.MIDDLE}, max_hours=100, assigned=100)
        assert score_teacher(t, ["scada"], hours_needed=20).hours_fit == 0.0

    def test_the_four_parts_add_up_to_the_score(self):
        t = teacher(skills={"scada": Level.BEGINNER}, langs=("ru",), max_hours=100,
                    assigned=50)
        rec = score_teacher(t, ["scada", "hmi"], required_level=Level.MIDDLE,
                            hours_needed=40)
        assert round(rec.skill_fit + rec.level_fit + rec.language_fit + rec.hours_fit,
                     1) == rec.score

    def test_every_recommendation_explains_itself(self, teachers, syllabus):
        result = recommend_teachers(syllabus.modules[0], teachers)
        assert all(r.reasons for r in result.recommendations)

    def test_reasons_never_use_protected_attributes(self, teachers, syllabus):
        for module in syllabus.modules:
            for rec in recommend_teachers(module, teachers).recommendations:
                text = " ".join(rec.reasons + [w.message for w in rec.warnings])
                assert protected_attributes_in(text) == []

    def test_reasons_are_written_in_the_chosen_language(self, teachers, syllabus):
        texts = {
            lang: recommend_teachers(
                syllabus.modules[0], teachers, lang=lang
            ).recommendations[0].reasons[0]
            for lang in (Lang.RU, Lang.KK, Lang.EN)
        }
        assert len(set(texts.values())) == 3


class TestShortlist:
    def test_at_most_three_are_recommended(self, teachers, syllabus):
        for module in syllabus.modules:
            assert len(recommend_teachers(module, teachers).recommendations) <= 3

    def test_they_are_ordered_by_score(self, teachers, syllabus):
        scores = [r.score for r in
                  recommend_teachers(syllabus.modules[0], teachers).recommendations]
        assert scores == sorted(scores, reverse=True)

    def test_ties_break_deterministically(self):
        rows = [teacher("b", {"scada": Level.MIDDLE}), teacher("a", {"scada": Level.MIDDLE})]
        first = recommend_teachers(
            Module(id="m", title="SCADA-системы", order=1, hours_total=10,
                   topics=[Topic(id="t", title="SCADA", hours=10)]),
            rows,
        ).recommendations
        assert [r.teacher_id for r in first] == [
            r.teacher_id for r in recommend_teachers(
                Module(id="m", title="SCADA-системы", order=1, hours_total=10,
                       topics=[Topic(id="t", title="SCADA", hours=10)]),
                list(reversed(rows)),
            ).recommendations
        ]

    def test_the_right_specialist_wins_their_module(self, teachers, syllabus):
        m4 = next(m for m in syllabus.modules if m.id == "m4")
        assert recommend_teachers(m4, teachers).recommendations[0].full_name == \
               "Айнур Жаксыбекова"


class TestTrainingNeeded:
    def test_nobody_qualified_means_training_needed(self, teachers, syllabus):
        m3 = next(m for m in syllabus.modules if m.id == "m3")
        result = recommend_teachers(m3, teachers, extra_skills=["plc_diagnostics"])
        assert result.training_needed
        assert "Диагностика ПЛК" in result.training_note

    def test_the_note_names_the_skills_to_train_on(self):
        module = Module(id="m", title="Взрывозащита", order=1, hours_total=10,
                        topics=[Topic(id="t", title="Взрывозащищённое оборудование",
                                      hours=10)])
        result = recommend_teachers(module, [teacher("a", {"scada": Level.MIDDLE})])
        assert result.training_needed and result.training_note

    def test_a_well_staffed_module_is_not_flagged(self, teachers, syllabus):
        m1 = next(m for m in syllabus.modules if m.id == "m1")
        assert not recommend_teachers(m1, teachers).training_needed

    def test_a_teacher_below_the_level_does_not_count_as_covering_it(self):
        module = Module(id="m", title="SCADA-системы", order=1, hours_total=10,
                        topics=[Topic(id="t", title="SCADA-системы", hours=10)],
                        outcomes=[Outcome(id="o", text="Настраивает SCADA",
                                          level=Level.SENIOR)])
        result = recommend_teachers(module, [teacher("a", {"scada": Level.BEGINNER})])
        assert result.training_needed


class TestWorkload:
    def test_a_module_bigger_than_the_free_hours_warns_about_overload(self, teachers):
        module = Module(id="m", title="SCADA-системы", order=1, hours_total=500,
                        topics=[Topic(id="t", title="SCADA-системы", hours=500)])
        warned = [r for r in recommend_teachers(module, teachers).recommendations
                  if any(w.code == "overload" for w in r.warnings)]
        assert warned

    def test_a_teacher_close_to_the_ceiling_is_flagged_as_info_not_a_block(self):
        t = teacher("a", {"scada": Level.MIDDLE}, max_hours=100, assigned=85)
        rec = score_teacher(t, ["scada"], hours_needed=10)
        codes = {w.code: w.severity for w in rec.warnings}
        assert codes.get("near_capacity") == "info"

    def test_assignment_updates_the_load(self):
        t = teacher("a", {"scada": Level.MIDDLE}, max_hours=100, assigned=10)
        assign_teacher(t, 30)
        assert t.assigned_hours == 40 and t.free_hours == 60

    def test_assignment_warns_but_still_obeys_the_methodist(self):
        t = teacher("a", {"scada": Level.MIDDLE}, max_hours=100, assigned=90)
        warnings = assign_teacher(t, 30)
        assert any(w.code == "overload" for w in warnings)
        assert t.assigned_hours == 120, "the methodist's decision is applied anyway"


class TestModuleRequirements:
    def test_required_skills_come_from_the_module_text(self, syllabus):
        m4 = next(m for m in syllabus.modules if m.id == "m4")
        assert {"scada", "hmi", "industrial_networks"} <= set(module_required_skills(m4))

    def test_a_planned_new_topic_can_be_added_to_the_requirements(self, syllabus):
        m3 = next(m for m in syllabus.modules if m.id == "m3")
        assert "plc_diagnostics" in module_required_skills(m3, ["plc_diagnostics"])

    def test_required_level_comes_from_the_outcomes(self, syllabus):
        m3 = next(m for m in syllabus.modules if m.id == "m3")
        assert required_level_for(m3) is Level.MIDDLE
