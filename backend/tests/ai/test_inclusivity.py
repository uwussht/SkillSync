import pytest

from app.ai.fixtures import load_sample_vacancies
from app.ai.pipelines import analyze_vacancies, build_level_options
from app.ai.pipelines.inclusivity import (
    adaptations_for, find_exclusionary_requirements, protected_attributes_in,
)
from app.ai.schemas import Lang


class TestAdaptations:
    def test_all_four_needs_are_covered(self):
        assert {a.need for a in adaptations_for()} == {
            "visual", "hearing", "mobility", "learning"}

    def test_every_adaptation_keeps_the_same_outcome(self):
        assert all(a.same_outcome for a in adaptations_for())

    def test_adaptations_exist_in_each_language(self):
        texts = {lang: adaptations_for(lang)[0].description
                 for lang in (Lang.RU, Lang.KK, Lang.EN)}
        assert len(set(texts.values())) == 3

    def test_every_lesson_plan_carries_them(self):
        from app.ai.fixtures import load_sample_syllabus
        plans = build_level_options(
            "plc_diagnostics", load_sample_syllabus(),
            analyze_vacancies(load_sample_vacancies()).data["vacancies"],
        )
        assert all(len(p.adaptations) == 4 for p in plans)


class TestExclusionaryRequirements:
    @pytest.mark.parametrize("text,category", [
        ("- мужчины до 40 лет", "gender"),
        ("- возраст до 35 лет", "age"),
        ("- не старше 45", "age"),
        ("- без ограничений по здоровью", "physical"),
        ("- приятная внешность обязательна", "appearance"),
        ("- только граждане РК рассматриваются", "citizenship"),
        ("- male only candidates considered", "gender"),
    ])
    def test_it_flags_requirements_that_may_exclude_people(self, text, category):
        flags = find_exclusionary_requirements(text, "v1")
        assert category in {f.category for f in flags}

    @pytest.mark.parametrize("text", [
        "- опыт диагностики ПЛК от 3 лет",
        "- группа допуска по электробезопасности не ниже III",
        "- английский язык intermediate",
    ])
    def test_ordinary_job_requirements_are_not_flagged(self, text):
        assert find_exclusionary_requirements(text, "v1") == []

    def test_the_flag_quotes_the_requirement_verbatim(self):
        source = "Требования:\n- мужчины до 40 лет, без ограничений по здоровью\n"
        for flag in find_exclusionary_requirements(source, "v1"):
            assert flag.quote.verified and flag.quote.text in source

    def test_flags_are_for_review_not_for_rejection(self):
        rows = analyze_vacancies(load_sample_vacancies()).data["vacancies"]
        flagged = [v for v in rows if v.inclusivity_flags]
        assert flagged, "the sample set contains requirements worth reviewing"
        for vacancy in flagged:
            assert vacancy.relevant, "a flag must not exclude the vacancy itself"
            assert all(not f.reviewed for f in vacancy.inclusivity_flags)

    def test_the_explanation_asks_a_human_to_judge(self):
        flags = find_exclusionary_requirements("- возраст до 35 лет", "v1")
        assert "Проверьте" in flags[0].explanation

    def test_detection_works_with_no_llm_available(self):
        rows = analyze_vacancies(load_sample_vacancies(),
                                 region="Атырау").data["vacancies"]
        assert sum(len(v.inclusivity_flags) for v in rows) >= 4
        assert sum(1 for v in rows if v.inclusivity_flags) >= 3


class TestProtectedAttributesGuard:
    def test_it_catches_protected_attributes(self):
        assert protected_attributes_in("рекомендуем, так как это мужчина") == ["gender"]
        assert protected_attributes_in("candidate has a disability") == ["disability"]

    def test_clean_reasoning_passes(self):
        assert protected_attributes_in(
            "Знает диагностику ПЛК на среднем уровне, 40 свободных часов"
        ) == []

    def test_no_generated_lesson_plan_mentions_them(self):
        from app.ai.fixtures import load_sample_syllabus
        plans = build_level_options(
            "plc_diagnostics", load_sample_syllabus(),
            analyze_vacancies(load_sample_vacancies()).data["vacancies"],
        )
        for plan in plans:
            text = " ".join([plan.outcome, plan.assessment_task,
                             *(s.title for s in plan.steps),
                             *(w.message for w in plan.warnings)])
            assert protected_attributes_in(text) == []

    def test_no_generated_suggestion_mentions_them(self):
        from app.ai.fixtures import (
            load_sample_mentor_reviews, load_sample_syllabus,
        )
        from app.ai.pipelines import (
            analyze_gaps, analyze_mentor_reviews, suggest_changes,
        )
        syllabus = load_sample_syllabus()
        vacancies = analyze_vacancies(load_sample_vacancies()).data["vacancies"]
        gaps = analyze_gaps(syllabus, vacancies,
                            analyze_mentor_reviews(load_sample_mentor_reviews()))
        for suggestion in suggest_changes(syllabus, gaps):
            assert protected_attributes_in(
                f"{suggestion.title} {suggestion.rationale}"
            ) == []


class TestOneListForBothSides:
    """The importer, the API and the AI pipelines flag the same requirements.

    Two lists existed, and each held categories the other missed. These tests pin
    the union, so a category cannot quietly go missing from one side again.
    """

    def test_every_category_has_a_code_and_an_explanation(self):
        from app.ai.pipelines.inclusivity import (
            _EXPLANATIONS, _PATTERNS, FLAG_CODES,
        )

        for category, _pattern, key in _PATTERNS:
            assert category in FLAG_CODES, category
            assert key in _EXPLANATIONS, key
            assert set(_EXPLANATIONS[key]) == {Lang.RU, Lang.KK, Lang.EN}, key

    @pytest.mark.parametrize("text,code", [
        ("Требования: возраст до 35 лет.", "age_limit"),
        ("Только мужчины.", "gender_requirement"),
        ("Приятная внешность обязательна.", "appearance_requirement"),
        ("Медицинских противопоказаний нет.", "health_requirement"),
        ("Национальность указывать обязательно.", "nationality_requirement"),
        ("Инвалидам предоставляется квота.", "disability_mention"),
        ("Семейное положение: не женат.", "marital_status"),
        ("Наличие личного автомобиля.", "own_car_requirement"),
    ])
    def test_the_union_of_both_lists_is_covered(self, text, code):
        from app.services.inclusivity import scan_text

        assert code in {f["code"] for f in scan_text(text)}

    def test_an_ordinary_technical_requirement_is_not_flagged(self):
        from app.services.inclusivity import scan_text

        assert scan_text("Требуется опыт работы с ПЛК Siemens и знание Modbus.") == []

    def test_both_sides_agree_on_what_a_vacancy_contains(self):
        """The database side and the schema side read one text the same way."""
        from app.ai.pipelines.inclusivity import find_exclusionary_requirements
        from app.services.inclusivity import scan_text

        text = ("Инженер КИПиА. Требования: возраст до 35 лет, только мужчины, "
                "приятная внешность.")
        from_db_side = {f["category"] for f in scan_text(text)}
        from_schemas = {f.category for f in find_exclusionary_requirements(text, "v1")}
        assert from_schemas <= from_db_side
        assert {"age", "gender", "appearance"} <= from_db_side

    def test_a_flag_never_rejects_anything_it_only_asks(self):
        from app.services.inclusivity import scan_text

        for flag in scan_text("Требования: возраст до 35 лет, только мужчины."):
            assert flag["needs_human_review"] is True
            assert flag["explanation"].strip()
