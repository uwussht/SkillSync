# -*- coding: utf-8 -*-
"""Stability, and the route it decides: syllabus, course or watch list."""
from datetime import date, timedelta

import pytest

from app.ai.normalize.products import split_skill
from app.ai.schemas import (
    ConfidenceBreakdown, Lang, Quote, Route, SkillKind, SkillMention,
    SourceType, StabilityLabel, Vacancy,
)
from app.ai.scoring import (
    BREADTH_MAX, DEMAND_HISTORY_MAX, VENDOR_NEUTRALITY_MAX,
    route_for, stability_for_skill, stability_label_for,
)

TODAY = date(2026, 6, 1)
CORE = "plc_programming"


def vac(vid: str, employer: str, days_ago: int, *, skill: str = CORE) -> Vacancy:
    return Vacancy(
        id=vid, title="Инженер", employer=employer, employer_key=employer.lower(),
        posted_at=TODAY - timedelta(days=days_ago),
        raw_text="программирование ПЛК",
        skills=[SkillMention(raw_text="программирование ПЛК", canonical=skill)],
        quotes=[Quote(text="программирование ПЛК", source_type=SourceType.VACANCY,
                      source_id=vid, employer=employer, verified=True)],
    )


def spread(n: int, *, days_ago: int = 10) -> list[Vacancy]:
    return [vac(f"v{i}", f"Employer {i}", days_ago) for i in range(n)]


class TestVendorNeutrality:
    def test_a_general_skill_earns_the_whole_weight(self):
        s = stability_for_skill(split_skill("программирование ПЛК"), spread(5), today=TODAY)
        assert s.vendor_neutrality_points == VENDOR_NEUTRALITY_MAX

    def test_a_product_earns_half(self):
        s = stability_for_skill(split_skill("TIA Portal"), spread(5), today=TODAY)
        assert s.vendor_neutrality_points == VENDOR_NEUTRALITY_MAX / 2

    def test_a_pinned_release_earns_nothing(self):
        s = stability_for_skill(split_skill("TIA Portal V18"), spread(5), today=TODAY)
        assert s.vendor_neutrality_points == 0
        assert s.kind is SkillKind.VERSIONED


class TestDemandHistory:
    def test_demand_visible_for_over_a_year_earns_the_whole_weight(self):
        rows = [vac("v1", "A", 400), vac("v2", "B", 5)]
        s = stability_for_skill(split_skill("программирование ПЛК"), rows, today=TODAY)
        assert s.demand_history_points == DEMAND_HISTORY_MAX
        assert s.demand_span_days == 395

    def test_demand_that_appeared_this_month_earns_nothing(self):
        rows = [vac("v1", "A", 20), vac("v2", "B", 5)]
        s = stability_for_skill(split_skill("программирование ПЛК"), rows, today=TODAY)
        assert s.demand_history_points == 0

    def test_a_single_posting_has_no_history(self):
        s = stability_for_skill(split_skill("программирование ПЛК"), [vac("v1", "A", 300)],
                                today=TODAY)
        assert s.demand_span_days == 0 and s.demand_history_points == 0


class TestBreadth:
    def test_five_employers_earn_the_whole_weight(self):
        s = stability_for_skill(split_skill("программирование ПЛК"), spread(5), today=TODAY)
        assert s.breadth_points == BREADTH_MAX

    def test_one_employer_earns_a_fifth(self):
        s = stability_for_skill(split_skill("программирование ПЛК"), spread(1), today=TODAY)
        assert s.breadth_points == pytest.approx(BREADTH_MAX / 5)


class TestTheBreakdownItself:
    def test_the_parts_add_up_to_the_total(self):
        s = stability_for_skill(split_skill("TIA Portal V18"), spread(4), today=TODAY)
        assert s.total == pytest.approx(
            s.vendor_neutrality_points + s.demand_history_points
            + s.breadth_points + s.curriculum_fit_points
        )
        assert s.total <= 100

    def test_every_breakdown_carries_reasons_a_methodist_can_read(self):
        s = stability_for_skill(split_skill("TIA Portal V18"), spread(4), today=TODAY)
        assert s.reasons and all(r.strip() for r in s.reasons)
        assert any("TIA Portal V18" in r for r in s.reasons)

    def test_the_reasons_follow_the_requested_language(self):
        s = stability_for_skill(split_skill("TIA Portal V18"), spread(4),
                                today=TODAY, lang=Lang.EN)
        assert any("release" in r for r in s.reasons)

    @pytest.mark.parametrize("total,label", [
        (100, StabilityLabel.STABLE), (70, StabilityLabel.STABLE),
        (69.9, StabilityLabel.SHIFTING), (40, StabilityLabel.SHIFTING),
        (39.9, StabilityLabel.VOLATILE), (0, StabilityLabel.VOLATILE),
    ])
    def test_the_label_follows_the_total(self, total, label):
        assert stability_label_for(total) is label


class TestTheRoute:
    def _route(self, wording, rows, *, employers=None, core_covered=False):
        split = split_skill(wording)
        stability = stability_for_skill(split, rows, today=TODAY)
        confidence = ConfidenceBreakdown(unique_employers=employers or 0)
        return route_for(split, stability, confidence, core_covered=core_covered)

    def test_too_few_employers_means_watch_and_change_nothing(self):
        d = self._route("программирование ПЛК", spread(2))
        assert d.route is Route.WATCH_LIST
        assert "2" in d.reason

    def test_a_stable_in_demand_skill_goes_into_the_syllabus(self):
        rows = spread(5) + [vac("old", "Employer 9", 400)]
        d = self._route("программирование ПЛК", rows)
        assert d.route is Route.SYLLABUS

    def test_a_versioned_skill_in_demand_becomes_a_course(self):
        rows = spread(5) + [vac("old", "Employer 9", 400)]
        d = self._route("Siemens TIA Portal V18", rows)
        assert d.route is Route.COURSE
        assert "TIA Portal V18" in d.reason

    def test_a_course_also_asks_for_the_stable_core_when_it_is_missing(self):
        rows = spread(5) + [vac("old", "Employer 9", 400)]
        d = self._route("Siemens TIA Portal V18", rows)
        assert d.also_syllabus_core == "plc_programming"

    def test_it_does_not_ask_twice_when_the_core_is_already_taught(self):
        rows = spread(5) + [vac("old", "Employer 9", 400)]
        d = self._route("Siemens TIA Portal V18", rows, core_covered=True)
        assert d.also_syllabus_core is None

    def test_a_general_skill_is_never_sent_to_a_course(self):
        """There is nothing changing to teach in one - only demand decides."""
        d = self._route("программирование ПЛК", spread(3))
        assert d.route is Route.SYLLABUS
        assert "перепроверьте" in d.reason      # but it says the demand is young

    def test_the_decision_carries_the_numbers_it_was_made_from(self):
        rows = spread(5)
        d = self._route("Siemens TIA Portal V18", rows)
        assert d.stability.total and d.stability.unique_employers == 5
