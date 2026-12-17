import pytest

from app.ai.cli import SAMPLE_TODAY
from app.ai.fixtures import (
    load_sample_employer_test, load_sample_mentor_reviews, load_sample_syllabus,
    load_sample_vacancies,
)
from app.ai.pipelines import (
    analyze_employer_test, analyze_gaps, analyze_mentor_reviews, analyze_vacancies,
    attach_test_evidence, generate_practice_test, readiness_with_suggestions,
    set_task_coverage, suggest_from_test,
)
from app.ai.pipelines.employer_tests import (
    aggregate_practice_results, looks_copied,
)
from app.ai.schemas import Coverage, Lang, SuggestionStatus
from app.ai.scoring import test_readiness as compute_readiness


@pytest.fixture
def test_and_syllabus():
    employer_test = load_sample_employer_test()
    employer_test.permission_confirmed = True
    syllabus = load_sample_syllabus()
    analyze_employer_test(employer_test, syllabus)
    return employer_test, syllabus


class TestPermissionGate:
    def test_an_unconfirmed_test_is_not_analyzed(self):
        employer_test = load_sample_employer_test()
        assert employer_test.permission_confirmed is False, "sample starts unconfirmed"
        result = analyze_employer_test(employer_test, load_sample_syllabus())
        assert not result.ok
        assert result.warnings[0].code == "permission_not_confirmed"
        assert result.warnings[0].severity == "blocker"

    def test_no_practice_test_is_generated_without_permission(self):
        result = generate_practice_test(load_sample_employer_test())
        assert not result.ok and result.data is None

    def test_confirming_permission_unblocks_it(self):
        employer_test = load_sample_employer_test()
        employer_test.permission_confirmed = True
        assert analyze_employer_test(employer_test, load_sample_syllabus()).ok


class TestSampleTest:
    def test_shape_matches_the_demo_script(self):
        employer_test = load_sample_employer_test()
        assert len(employer_test.tasks) == 20
        assert sum(t.points for t in employer_test.tasks) == 100
        assert employer_test.is_sample

    def test_the_test_asks_about_plc_diagnostics(self, test_and_syllabus):
        employer_test, _ = test_and_syllabus
        assert [t for t in employer_test.tasks if t.skill_key == "plc_diagnostics"]


class TestClassification:
    def test_every_task_gets_a_status_and_an_explanation(self, test_and_syllabus):
        employer_test, _ = test_and_syllabus
        assert all(t.coverage and t.explanation for t in employer_test.tasks)

    def test_a_skill_the_programme_lacks_is_not_covered(self, test_and_syllabus):
        employer_test, _ = test_and_syllabus
        plc = [t for t in employer_test.tasks if t.skill_key == "plc_diagnostics"]
        assert all(t.coverage is Coverage.NOT for t in plc)

    def test_a_task_above_the_level_taught_is_only_partly_covered(self, test_and_syllabus):
        employer_test, _ = test_and_syllabus
        partly = [t for t in employer_test.tasks if t.coverage is Coverage.PARTLY]
        assert partly and all(t.module_id for t in partly)

    def test_task_quotes_are_verbatim_in_the_uploaded_test(self, test_and_syllabus):
        employer_test, _ = test_and_syllabus
        for task in employer_test.tasks:
            assert task.quote and task.quote.verified
            assert task.quote.text in employer_test.raw_text

    def test_a_single_signal_match_says_so_instead_of_pretending(self, test_and_syllabus):
        employer_test, _ = test_and_syllabus
        weak = [t for t in employer_test.tasks if "проверьте сопоставление" in t.explanation]
        assert weak, "weak matches must be visible to the methodist"

    def test_explanations_follow_the_interface_language(self):
        employer_test = load_sample_employer_test()
        employer_test.permission_confirmed = True
        analyze_employer_test(employer_test, load_sample_syllabus(), lang=Lang.EN)
        assert any("programme" in t.explanation or "check" in t.explanation
                   for t in employer_test.tasks)


class TestMethodistOverride:
    def test_an_override_changes_the_status_and_the_score(self, test_and_syllabus):
        employer_test, _ = test_and_syllabus
        before = compute_readiness(employer_test.tasks).score
        task = next(t for t in employer_test.tasks if t.coverage is Coverage.NOT)
        set_task_coverage(employer_test, task.id, Coverage.COVERED, "Закрыто практикой")
        after = compute_readiness(employer_test.tasks).score
        assert after > before and task.corrected_by_methodist

    def test_a_corrected_task_is_not_overwritten_by_re_analysis(self, test_and_syllabus):
        employer_test, syllabus = test_and_syllabus
        task = next(t for t in employer_test.tasks if t.coverage is Coverage.NOT)
        set_task_coverage(employer_test, task.id, Coverage.COVERED)
        analyze_employer_test(employer_test, syllabus)
        assert task.coverage is Coverage.COVERED


class TestReadinessReporting:
    def test_readiness_is_arithmetic_over_the_statuses(self, test_and_syllabus):
        employer_test, _ = test_and_syllabus
        expected = sum(
            (t.points or 0) * {Coverage.COVERED: 1, Coverage.PARTLY: 0.5,
                               Coverage.NOT: 0}[t.coverage]
            for t in employer_test.tasks
        )
        assert compute_readiness(employer_test.tasks).points_earned == expected

    def test_before_and_after_the_proposed_changes(self, test_and_syllabus):
        employer_test, syllabus = test_and_syllabus
        suggestions = suggest_from_test(employer_test, syllabus)
        accepted = [s.model_copy(update={"status": SuggestionStatus.ACCEPTED})
                    for s in suggestions]
        result = readiness_with_suggestions(employer_test, accepted)
        assert result.score < result.projected_score

    def test_pending_suggestions_do_not_move_readiness(self, test_and_syllabus):
        employer_test, syllabus = test_and_syllabus
        result = readiness_with_suggestions(
            employer_test, suggest_from_test(employer_test, syllabus)
        )
        assert result.score == result.projected_score

    def test_the_disclaimer_travels_with_the_number(self, test_and_syllabus):
        employer_test, _ = test_and_syllabus
        assert "does not predict student results" in compute_readiness(
            employer_test.tasks
        ).note


class TestEvidenceRules:
    def test_a_test_adds_evidence_but_not_demand(self, test_and_syllabus):
        employer_test, syllabus = test_and_syllabus
        vacancies = analyze_vacancies(load_sample_vacancies()).data["vacancies"]
        reviews = analyze_mentor_reviews(load_sample_mentor_reviews())
        gaps = analyze_gaps(syllabus, vacancies, reviews, today=SAMPLE_TODAY)
        gap = next(g for g in gaps if g.skill_key == "plc_diagnostics")
        employers_before = gap.unique_employers
        evidence_before = len(gap.evidence)
        confidence_before = gap.confidence.total

        attach_test_evidence(gaps, employer_test)

        assert gap.unique_employers == employers_before
        assert gap.confidence.total == confidence_before
        assert len(gap.evidence) > evidence_before
        assert gap.test_task_ids

    def test_test_evidence_says_one_company_is_not_demand(self, test_and_syllabus):
        employer_test, syllabus = test_and_syllabus
        vacancies = analyze_vacancies(load_sample_vacancies()).data["vacancies"]
        gaps = attach_test_evidence(
            analyze_gaps(syllabus, vacancies, today=SAMPLE_TODAY), employer_test
        )
        notes = [e.note for g in gaps for e in g.evidence if e.note]
        assert any("не делает навык востребованным" in n for n in notes)


class TestSuggestionsFromTest:
    def test_only_tasks_that_are_not_fully_covered_produce_suggestions(self, test_and_syllabus):
        employer_test, syllabus = test_and_syllabus
        covered = {t.skill_key for t in employer_test.tasks
                   if t.coverage is Coverage.COVERED}
        uncovered = {t.skill_key for t in employer_test.tasks
                     if t.coverage is not Coverage.COVERED}
        keys = {s.skill_key for s in suggest_from_test(employer_test, syllabus)}
        assert keys <= uncovered
        assert not (keys & (covered - uncovered))

    def test_the_biggest_point_loss_is_proposed_first(self, test_and_syllabus):
        employer_test, syllabus = test_and_syllabus
        first = suggest_from_test(employer_test, syllabus)[0]
        assert first.skill_key == "plc_diagnostics"

    def test_suggestions_start_pending_and_carry_task_quotes(self, test_and_syllabus):
        employer_test, syllabus = test_and_syllabus
        for suggestion in suggest_from_test(employer_test, syllabus):
            assert suggestion.status is SuggestionStatus.PENDING
            assert all(e.quote.verified for e in suggestion.evidence)


class TestPracticeTest:
    def test_it_covers_the_same_skills_and_levels(self, test_and_syllabus):
        employer_test, _ = test_and_syllabus
        practice = generate_practice_test(employer_test).data
        wanted = {(t.skill_key, t.level) for t in employer_test.tasks if t.skill_key}
        produced = {(t.skill_key, t.level) for t in practice.tasks}
        assert produced == wanted

    def test_no_generated_task_copies_a_company_task(self, test_and_syllabus):
        employer_test, _ = test_and_syllabus
        originals = [t.text for t in employer_test.tasks]
        practice = generate_practice_test(employer_test).data
        assert practice.tasks
        for task in practice.tasks:
            assert task.text not in originals
            assert not looks_copied(task.text, originals)

    def test_the_copy_check_actually_catches_a_copy(self, test_and_syllabus):
        employer_test, _ = test_and_syllabus
        original = employer_test.tasks[0].text
        assert looks_copied(original, [original])
        assert looks_copied(original.replace("Опишите", "Расскажите"), [original])

    def test_every_practice_task_has_a_rubric(self, test_and_syllabus):
        employer_test, _ = test_and_syllabus
        practice = generate_practice_test(employer_test).data
        assert all(t.rubric for t in practice.tasks)

    def test_it_states_that_company_tasks_are_not_copied(self, test_and_syllabus):
        employer_test, _ = test_and_syllabus
        assert "не копируются" in generate_practice_test(employer_test).data.disclaimer

    def test_it_can_be_generated_in_each_language(self, test_and_syllabus):
        employer_test, _ = test_and_syllabus
        texts = {
            lang: generate_practice_test(employer_test, lang=lang).data.tasks[0].text
            for lang in (Lang.RU, Lang.KK, Lang.EN)
        }
        assert len(set(texts.values())) == 3


class TestPracticeResults:
    def test_results_are_averaged_per_skill(self):
        rows = [{"skill_key": "plc_diagnostics", "score": 60, "students": 12},
                {"skill_key": "plc_diagnostics", "score": 80, "students": 10},
                {"skill_key": "scada", "score": 90, "students": 11}]
        results = aggregate_practice_results(rows)
        plc = next(r for r in results if r.skill_key == "plc_diagnostics")
        assert plc.average_score == 70.0 and plc.students_count == 22

    def test_results_are_separate_from_readiness(self, test_and_syllabus):
        employer_test, _ = test_and_syllabus
        before = compute_readiness(employer_test.tasks).score
        aggregate_practice_results([{"skill_key": "plc_diagnostics", "score": 95}])
        assert compute_readiness(employer_test.tasks).score == before
