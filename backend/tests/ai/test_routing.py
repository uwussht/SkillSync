# -*- coding: utf-8 -*-
"""The decision screen, end to end on the sample data."""
from datetime import date

import pytest

from app.ai.fixtures import (
    load_sample_courses, load_sample_mentor_reviews, load_sample_requests,
    load_sample_syllabus, load_sample_vacancies,
)
from app.ai.pipelines.gaps import analyze_gaps
from app.ai.pipelines.mentors import analyze_mentor_reviews
from app.ai.pipelines.requests import analyze_requests
from app.ai.pipelines.routing import decide, decide_all, summary
from app.ai.pipelines.vacancies import analyze_vacancies
from app.ai.scoring import WATCH_LIST_BELOW
from app.ai.schemas import Route, SkillKind

TODAY = date(2026, 6, 1)


@pytest.fixture(scope="module")
def decisions():
    vacancies = analyze_vacancies(load_sample_vacancies()).data["vacancies"]
    requests = analyze_requests(load_sample_requests()).data["requests"]
    gaps = analyze_gaps(load_sample_syllabus(), vacancies,
                        analyze_mentor_reviews(load_sample_mentor_reviews()), today=TODAY)
    return decide_all(gaps, vacancies, requests=requests,
                      courses=load_sample_courses(), today=TODAY)


def one(decisions, key):
    return next(d for d in decisions if d.gap.skill_key == key)


class TestTheHeadlineResult:
    """The plan's own example: TIA Portal V18 becomes one change and one course."""

    def test_plc_programming_is_routed_to_a_course(self, decisions):
        assert one(decisions, "plc_programming").route is Route.COURSE

    def test_because_the_demand_is_pinned_to_a_release(self, decisions):
        d = one(decisions, "plc_programming")
        assert d.split.changing == "TIA Portal V18"
        assert d.split.kind is SkillKind.MIXED
        assert d.split.version == "V18"

    def test_and_it_comes_with_a_course_to_look_at(self, decisions):
        d = one(decisions, "plc_programming")
        assert d.course is not None
        assert d.course.recommendation

    def test_the_stable_core_is_still_named(self, decisions):
        d = one(decisions, "plc_programming")
        assert d.split.stable_core == "plc_programming"

    def test_the_company_that_asked_is_named(self, decisions):
        asked = one(decisions, "plc_programming").asked_by
        assert "ТОО «Темир Автоматика»" in asked      # "our lines run on TIA Portal V18"


class TestTheFourRoutes:
    def test_every_skill_lands_on_exactly_one_route(self, decisions):
        counts = summary(decisions)
        assert sum(counts.values()) == len(decisions)
        assert set(counts) == {r.value for r in Route}

    def test_a_stable_skill_in_demand_goes_to_the_syllabus(self, decisions):
        assert one(decisions, "plc_diagnostics").route is Route.SYLLABUS

    def test_a_skill_the_evidence_does_not_carry_is_only_watched(self, decisions):
        """"Unclear: a new skill seen in one vacancy" - the table's own example.

        The watch list is about how much evidence there is, so any one of three
        things puts a skill on it: too few employers, too short a history, or a
        stability total below the floor. It used to be the total alone, which let a
        skill asked for by a single employer past the test whenever its one advert
        happened to be recent.
        """
        from app.ai.scoring import IN_DEMAND_MIN_EMPLOYERS

        watched = [d for d in decisions if d.route is Route.WATCH_LIST]
        assert watched
        for d in watched:
            stability = d.gap.stability
            assert (stability.unique_employers < IN_DEMAND_MIN_EMPLOYERS
                    or not stability.enough_history
                    or stability.total < WATCH_LIST_BELOW), d.gap.skill_key

    def test_what_needs_acting_on_is_listed_first(self, decisions):
        routes = [d.route for d in decisions]
        order = [Route.SYLLABUS, Route.COURSE, Route.COMPANY_TRAINING, Route.WATCH_LIST]
        assert routes == sorted(routes, key=order.index)

    def test_every_decision_explains_itself(self, decisions):
        for d in decisions:
            assert d.reason.strip(), d.gap.skill_key


class TestWhatTheDecisionCarries:
    def test_the_gap_keeps_its_split_stability_and_route(self, decisions):
        gap = one(decisions, "plc_programming").gap
        assert gap.split is not None
        assert gap.stability.total > 0
        assert gap.route is not None

    def test_the_route_carries_the_numbers_it_was_made_from(self, decisions):
        gap = one(decisions, "plc_programming").gap
        assert gap.route.stability.total == gap.stability.total
        assert gap.route.confidence.total == gap.confidence.total

    def test_requests_are_linked_to_the_gap_they_support(self, decisions):
        ids = one(decisions, "plc_programming").gap.request_ids
        assert ids and all(i.startswith("req-") for i in ids)

    def test_evidence_travels_with_the_decision(self, decisions):
        d = one(decisions, "plc_diagnostics")
        assert d.evidence and all(e.quote.verified for e in d.evidence)


class TestItRunsOffline:
    def test_deciding_never_calls_the_model(self, monkeypatch):
        import app.ai.llm as llm

        def explode(*a, **k):
            raise AssertionError("routing must not call the model")

        monkeypatch.setattr(llm.LLMClient, "_post", explode)
        vacancies = analyze_vacancies(load_sample_vacancies()).data["vacancies"]
        gaps = analyze_gaps(load_sample_syllabus(), vacancies, today=TODAY)
        assert decide_all(gaps, vacancies, courses=load_sample_courses(), today=TODAY)

    def test_deciding_one_gap_does_not_need_requests_or_courses(self):
        vacancies = analyze_vacancies(load_sample_vacancies()).data["vacancies"]
        gaps = analyze_gaps(load_sample_syllabus(), vacancies, today=TODAY)
        d = decide(gaps[0], vacancies, today=TODAY)
        assert d.route in set(Route)


class TestACompanyAskIsAGapToo:
    """A skill nobody advertised and a company asked for by name is still a gap.

    analyze_gaps drew its skills from vacancies, mentor reviews and employer tests,
    so a skill that only a company request named never became a gap, and decide_all
    runs over gaps - which is how the sample's one company_internal skill fell off
    the decision screen altogether while the API's recalculate still routed it.
    """

    def _decisions(self):
        from app.ai.fixtures import load_sample_requests
        from app.ai.pipelines.requests import analyze_requests

        vacancies = analyze_vacancies(load_sample_vacancies()).data["vacancies"]
        requests = analyze_requests(load_sample_requests()).data["requests"]
        gaps = analyze_gaps(load_sample_syllabus(), vacancies,
                            requests=requests, today=TODAY)
        return decide_all(gaps, vacancies, requests=requests,
                          courses=load_sample_courses(), today=TODAY), vacancies

    def test_a_request_only_skill_reaches_the_decision_screen(self):
        decisions, _ = self._decisions()
        internal = [d for d in decisions if d.route is Route.COMPANY_TRAINING]
        assert internal, "the company_internal skill must be routed, not dropped"
        assert all(d.asked_by for d in internal), "and it must say who asked"

    def test_all_four_routes_are_demonstrated(self):
        decisions, _ = self._decisions()
        assert {d.route for d in decisions} == set(Route)

    def test_a_request_alone_does_not_make_a_skill_in_demand(self):
        """One company's voice is evidence, never three employers' demand."""
        from app.ai.fixtures import load_sample_requests
        from app.ai.pipelines.requests import analyze_requests

        vacancies = analyze_vacancies(load_sample_vacancies()).data["vacancies"]
        requests = analyze_requests(load_sample_requests()).data["requests"]
        with_requests = analyze_gaps(load_sample_syllabus(), vacancies,
                                     requests=requests, today=TODAY)
        without = analyze_gaps(load_sample_syllabus(), vacancies, today=TODAY)

        counts = {g.skill_key: g.unique_employers for g in without}
        for gap in with_requests:
            if gap.skill_key in counts:
                assert gap.unique_employers == counts[gap.skill_key], gap.skill_key
            else:
                assert gap.unique_employers == 0, gap.skill_key
                assert not gap.in_demand, gap.skill_key

    def test_a_request_only_gap_still_carries_its_quote(self):
        decisions, _ = self._decisions()
        new_keys = {g.skill_key for g in analyze_gaps(
            load_sample_syllabus(),
            analyze_vacancies(load_sample_vacancies()).data["vacancies"],
            today=TODAY,
        )}
        fresh = [d for d in decisions if d.gap.skill_key not in new_keys]
        assert fresh, "the sample has request-only skills"
        for d in fresh:
            assert d.gap.evidence, d.gap.skill_key
            assert all(e.quote.verified for e in d.gap.evidence)
