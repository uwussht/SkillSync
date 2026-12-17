from datetime import date, timedelta

import pytest

from app.ai.schemas import (
    ConfidenceLabel, Coverage, GapStatus, MentorReview, Quote, SkillGap,
    SkillMention, SourceType, Suggestion, SuggestionKind, SuggestionStatus,
    TestTask as TaskModel, Vacancy,
)
from app.ai.scoring import (
    confidence_for_skill, match_score, projected_match_score,
    projected_test_readiness,
)
from app.ai.scoring import test_readiness as compute_readiness

TODAY = date(2026, 6, 1)
SKILL = "plc_diagnostics"


def vac(id, employer, days_ago=10, skill=SKILL, quote=None, relevant=True, dup=None):
    return Vacancy(
        id=id, title="Инженер АСУ ТП", employer=employer, employer_key=employer.lower(),
        posted_at=TODAY - timedelta(days=days_ago), relevant=relevant, duplicate_of=dup,
        skills=[SkillMention(raw_text="диагностика ПЛК", canonical=skill)],
        quotes=[Quote(text=quote, source_type=SourceType.VACANCY, source_id=id,
                      verified=True)] if quote else [],
    )


def gap(key, employers, status=GapStatus.TO_ADD, reason=None):
    return SkillGap(skill_key=key, unique_employers=employers, status=status,
                    exclusion_reason=reason, in_demand=employers >= 3)


class TestConfidence:
    def test_five_employers_give_full_employer_points(self):
        rows = [vac(str(i), f"E{i}") for i in range(5)]
        assert confidence_for_skill(SKILL, rows, today=TODAY).unique_employers_points == 40

    def test_employer_points_scale_below_five(self):
        rows = [vac(str(i), f"E{i}") for i in range(2)]
        assert confidence_for_skill(SKILL, rows, today=TODAY).unique_employers_points == 16

    def test_duplicates_and_irrelevant_do_not_raise_the_employer_count(self):
        rows = [vac("1", "A"), vac("2", "A", dup="1"), vac("3", "B", relevant=False)]
        assert confidence_for_skill(SKILL, rows, today=TODAY).unique_employers == 1

    def test_recent_posting_gives_full_recency_points(self):
        assert confidence_for_skill(SKILL, [vac("1", "A", days_ago=89)],
                                    today=TODAY).recency_points == 20

    def test_old_posting_loses_recency_points(self):
        c = confidence_for_skill(SKILL, [vac("1", "A", days_ago=400)], today=TODAY)
        assert c.recency_points == 0

    def test_mentor_confirmation_is_worth_twenty(self):
        review = MentorReview(id="m1", author="Мастер", text="Нужна диагностика ПЛК на месте")
        c = confidence_for_skill(SKILL, [vac("1", "A")], [review], today=TODAY)
        assert c.mentor_points == 20 and c.mentor_confirmations == 1

    def test_skill_named_in_a_verified_quote_is_direct_evidence(self):
        rows = [vac("1", "A", quote="требуется диагностика ПЛК Siemens")]
        assert confidence_for_skill(SKILL, rows, today=TODAY).direct_evidence_points == 20

    def test_unverified_quote_is_not_direct_evidence(self):
        v = vac("1", "A", quote="требуется диагностика ПЛК Siemens")
        v.quotes[0].verified = False
        assert confidence_for_skill(SKILL, [v], today=TODAY).direct_evidence_points == 0

    def test_breakdown_sums_to_total_and_labels_match_the_spec(self):
        rows = [vac(str(i), f"E{i}", quote="нужна диагностика ПЛК постоянно")
                for i in range(5)]
        review = MentorReview(id="m1", author="M", text="диагностика ПЛК обязательна")
        c = confidence_for_skill(SKILL, rows, [review], today=TODAY)
        assert c.total == 100 and c.label is ConfidenceLabel.HIGH
        assert (c.unique_employers_points + c.recency_points + c.mentor_points
                + c.direct_evidence_points) == c.total

    @pytest.mark.parametrize("total,expected", [
        (100, ConfidenceLabel.HIGH), (75, ConfidenceLabel.HIGH),
        (74.9, ConfidenceLabel.MEDIUM), (50, ConfidenceLabel.MEDIUM),
        (49.9, ConfidenceLabel.LOW), (0, ConfidenceLabel.LOW),
    ])
    def test_label_thresholds(self, total, expected):
        from app.ai.scoring import label_for
        assert label_for(total) is expected

    def test_no_data_scores_zero_rather_than_failing(self):
        c = confidence_for_skill(SKILL, [], today=TODAY)
        assert c.total == 0 and c.label is ConfidenceLabel.LOW


class TestMatchScore:
    def test_only_skills_with_three_plus_employers_are_in_demand(self):
        gaps = [gap("a", 5, GapStatus.COVERED), gap("b", 3), gap("c", 2)]
        score = match_score(gaps)
        assert score.in_demand_total == 2 and score.covered == 1 and score.score == 50.0

    def test_excluded_skills_leave_the_denominator_but_need_a_reason(self):
        gaps = [gap("a", 5, GapStatus.COVERED),
                gap("b", 4, GapStatus.NOT_FOR_SPECIALTY, reason="учится на практике в вузе")]
        score = match_score(gaps)
        assert score.in_demand_total == 1 and score.score == 100.0
        assert gaps[1].exclusion_reason

    def test_learned_in_practice_counts_as_covered(self):
        """The methodist has judged the skill is acquired on placement."""
        gaps = [gap("a", 4, GapStatus.LEARNED_IN_PRACTICE), gap("b", 4, GapStatus.COVERED)]
        assert match_score(gaps).score == 100.0

    def test_accepting_a_suggestion_raises_the_projected_score_only(self):
        gaps = [gap("plc_diagnostics", 5), gap("scada", 4, GapStatus.COVERED)]
        sug = Suggestion(id="s1", kind=SuggestionKind.ADD_TOPIC, module_id="m1",
                         skill_key="plc_diagnostics", title="Добавить диагностику ПЛК",
                         status=SuggestionStatus.ACCEPTED)
        score = projected_match_score(gaps, [sug])
        assert score.score == 50.0 and score.projected_score == 100.0

    def test_rejected_suggestion_does_not_move_the_projection(self):
        gaps = [gap("plc_diagnostics", 5), gap("scada", 4, GapStatus.COVERED)]
        sug = Suggestion(id="s1", kind=SuggestionKind.ADD_TOPIC, module_id="m1",
                         skill_key="plc_diagnostics", title="x",
                         status=SuggestionStatus.REJECTED)
        assert projected_match_score(gaps, [sug]).projected_score == 50.0

    def test_no_in_demand_skills_scores_zero_not_a_crash(self):
        assert match_score([gap("a", 1)]).score == 0.0


class TestReadinessScore:
    def task(self, id, points, coverage, skill="plc_diagnostics"):
        return TaskModel(id=id, number=1, text="t", points=points, coverage=coverage,
                        skill_key=skill)

    def test_weights_are_full_half_zero(self):
        tasks = [self.task("1", 10, Coverage.COVERED),
                 self.task("2", 10, Coverage.PARTLY),
                 self.task("3", 10, Coverage.NOT)]
        r = compute_readiness(tasks)
        assert r.points_earned == 15 and r.points_total == 30 and r.score == 50.0

    def test_points_are_respected_not_task_counts(self):
        tasks = [self.task("1", 90, Coverage.COVERED), self.task("2", 10, Coverage.NOT)]
        assert compute_readiness(tasks).score == 90.0

    def test_equal_weight_when_the_test_gives_no_points(self):
        tasks = [self.task("1", None, Coverage.COVERED), self.task("2", None, Coverage.NOT)]
        r = compute_readiness(tasks)
        assert r.equal_weight_used is True and r.score == 50.0

    def test_methodist_override_changes_the_score(self):
        tasks = [self.task("1", 10, Coverage.NOT)]
        assert compute_readiness(tasks, {"1": Coverage.COVERED}).score == 100.0

    def test_readiness_before_and_after_accepted_changes(self):
        tasks = [self.task("1", 10, Coverage.NOT, "plc_diagnostics"),
                 self.task("2", 10, Coverage.COVERED, "scada")]
        sug = Suggestion(id="s1", kind=SuggestionKind.ADD_TOPIC, module_id="m1",
                         skill_key="plc_diagnostics", title="x",
                         status=SuggestionStatus.ACCEPTED)
        r = projected_test_readiness(tasks, [sug])
        assert r.score == 50.0 and r.projected_score == 100.0

    def test_empty_test_is_zero_not_a_division_error(self):
        assert compute_readiness([]).score == 0.0

    def test_disclaimer_is_always_attached(self):
        assert "does not predict student results" in compute_readiness([]).note
