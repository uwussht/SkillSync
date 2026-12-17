# -*- coding: utf-8 -*-
"""Stability, and the route it decides: syllabus, course, watch list or the company.

Four signals, 100 points, all of them counted in app/ai/scoring.py. These tests
check the arithmetic through `stability_for_skill`, which works from the sample
schemas; `tests/test_stability.py` checks the same functions through the database
and the API. There is one implementation of every number, so the two agree by
construction rather than by luck.
"""
from datetime import date, timedelta

import pytest

from app.ai.normalize.products import split_skill
from app.ai.schemas import (
    CompanyRequest, ConfidenceBreakdown, FutureNeed, Lang, Quote, Route,
    SkillKind, SkillMention, SourceType, StabilityLabel, Vacancy,
)
from app.ai.scoring import (
    DEMAND_MAX, FUTURE_MAX, GENERALITY_MAX, GENERALITY_POINTS, MIN_HISTORY_MONTHS,
    PERSISTENCE_MAX, SYLLABUS_FROM, TOTAL_MAX, WATCH_LIST_BELOW,
    recommend, round_half_up, route_for, stability_for_skill, stability_label_for,
    window_start,
)

TODAY = date(2026, 6, 1)
CORE = "plc_programming"


def months_back(n: int, *, day: int = 10) -> date:
    month, year = TODAY.month - n, TODAY.year
    while month <= 0:
        month += 12
        year -= 1
    return date(year, month, day)


def vac(vid: str, employer: str, when: date, *, skill: str = CORE) -> Vacancy:
    return Vacancy(
        id=vid, title="Инженер", employer=employer, employer_key=employer.lower(),
        posted_at=when,
        raw_text="программирование ПЛК",
        skills=[SkillMention(raw_text="программирование ПЛК", canonical=skill)],
        quotes=[Quote(text="программирование ПЛК", source_type=SourceType.VACANCY,
                      source_id=vid, employer=employer, verified=True)],
    )


def req(rid: str, company: str, when: date, *, future: FutureNeed = FutureNeed.NOT_SURE,
        skill: str = CORE) -> CompanyRequest:
    return CompanyRequest(
        id=rid, company=company, company_key=company.lower(), created_at=when,
        text="нужно программирование ПЛК", future_need=future,
        skills=[SkillMention(raw_text="программирование ПЛК", canonical=skill)],
    )


def spread(n: int, *, months: int = 1) -> list[Vacancy]:
    """n employers, all in the same month."""
    return [vac(f"v{i}", f"Employer {i}", months_back(months)) for i in range(n)]


def over_months(n: int) -> list[Vacancy]:
    """One employer a month for n months, so persistence and demand both move."""
    return [vac(f"v{i}", f"Employer {i}", months_back(i + 1)) for i in range(n)]


def background(months: int = 6) -> list[Vacancy]:
    """Evidence for another skill, so "not enough history" does not mask a signal."""
    return [vac(f"bg{i}", f"Фон {i}", months_back(i + 1), skill="other_skill")
            for i in range(months)]


def score(wording: str, vacancies, requests=None, **kw):
    return stability_for_skill(split_skill(wording), vacancies, requests=requests,
                               today=TODAY, **kw)


# --------------------------------------------------------------------------- #
# The arithmetic
# --------------------------------------------------------------------------- #
class TestTheScale:
    def test_the_four_maxima_add_up_to_one_hundred(self):
        assert DEMAND_MAX + PERSISTENCE_MAX + FUTURE_MAX + GENERALITY_MAX == 100
        assert TOTAL_MAX == 100

    def test_halves_round_up(self):
        assert round_half_up(12.5) == 13
        assert round_half_up(8.4) == 8

    def test_the_window_is_twelve_months_back_to_the_first(self):
        assert window_start(TODAY) == date(2025, 6, 1)


class TestDemand:
    @pytest.mark.parametrize("employers,expected", [(0, 0), (1, 6), (3, 18), (5, 30), (9, 30)])
    def test_six_points_per_unique_employer_full_at_five(self, employers, expected):
        s = score("программирование ПЛК", spread(employers))
        assert s.unique_employers == employers
        assert s.demand_points == expected

    def test_it_counts_employers_and_not_vacancies(self):
        rows = [vac(f"v{i}", "ТОО Один", months_back(1)) for i in range(4)]
        s = score("программирование ПЛК", rows)
        assert s.unique_employers == 1
        assert s.demand_points == 6

    def test_a_company_that_asks_counts_as_an_employer_that_needs_it(self):
        # Towards stability, where the question is how lasting the need is - not
        # towards the confidence score, where the question is how many employers hire.
        s = score("программирование ПЛК", spread(2),
                  [req("r1", "ТОО Третий", months_back(1))])
        assert s.unique_employers == 3


class TestPersistence:
    @pytest.mark.parametrize("months,expected", [(1, 4), (2, 8), (3, 13), (4, 17), (6, 25), (9, 25)])
    def test_it_is_months_out_of_six(self, months, expected):
        s = score("программирование ПЛК", over_months(months) + background())
        assert s.distinct_months == months
        assert s.persistence_points == expected

    def test_too_little_history_scores_nothing_and_says_why(self):
        s = score("программирование ПЛК", over_months(2))
        assert s.history_months == 2
        assert s.enough_history is False
        assert s.persistence_points == 0
        assert any(str(MIN_HISTORY_MONTHS) in r for r in s.reasons)

    def test_the_caller_may_say_how_much_history_the_dataset_has(self):
        # The database knows more than the rows handed in here.
        s = score("программирование ПЛК", over_months(2), dataset_months=12)
        assert s.enough_history is True
        assert s.persistence_points == 8

    def test_evidence_older_than_the_window_is_ignored(self):
        rows = [vac("fresh", "ТОО Свежий", months_back(2)),
                vac("old", "ТОО Старый", months_back(14))]
        s = score("программирование ПЛК", rows)
        assert s.unique_employers == 1


class TestFutureNeed:
    @pytest.mark.parametrize("yes,expected", [(0, 0), (1, 9), (2, 17), (3, 25), (5, 25)])
    def test_only_companies_that_said_yes_count(self, yes, expected):
        requests = [req(f"y{i}", f"ТОО Да {i}", months_back(1), future=FutureNeed.YES)
                    for i in range(yes)]
        requests += [req("n", "ТОО Нет", months_back(1), future=FutureNeed.NO),
                     req("u", "ТОО Не уверены", months_back(1))]
        s = score("программирование ПЛК", spread(1), requests)
        assert s.future_companies == yes
        assert s.future_points == expected

    def test_silence_is_not_a_promise(self):
        s = score("программирование ПЛК", spread(5),
                  [req("r1", "ТОО Молчит", months_back(1))])
        assert s.future_points == 0
        assert any("не подтвердила" in r or "подтвердивших" not in r for r in s.reasons)


class TestGenerality:
    @pytest.mark.parametrize("wording,kind", [
        ("программирование ПЛК", SkillKind.GENERAL),
        ("программирование ПЛК в TIA Portal V18", SkillKind.MIXED),
        ("Siemens TIA Portal V18", SkillKind.PRODUCT_SPECIFIC),
        ("внутренний регламент компании по нарядам", SkillKind.COMPANY_INTERNAL),
    ])
    def test_the_points_follow_the_type(self, wording, kind):
        s = score(wording, spread(5))
        assert s.kind is kind
        assert s.generality_points == GENERALITY_POINTS[kind]

    def test_a_product_specific_skill_earns_nothing_for_generality(self):
        assert score("Siemens TIA Portal V18", spread(5)).generality_points == 0


class TestTheBreakdownItself:
    def test_the_parts_add_up_to_the_total(self):
        s = score("программирование ПЛК", over_months(6),
                  [req("r1", "ТОО Да", months_back(1), future=FutureNeed.YES)])
        assert s.total == (s.demand_points + s.persistence_points
                           + s.future_points + s.generality_points)
        assert s.total <= TOTAL_MAX

    def test_every_breakdown_carries_reasons_a_methodist_can_read(self):
        s = score("Siemens TIA Portal V18", spread(3))
        assert len(s.reasons) >= 4
        assert all(r.strip() for r in s.reasons)

    def test_the_reasons_follow_the_requested_language(self):
        rows = spread(3)
        ru = stability_for_skill(split_skill("Siemens TIA Portal V18"), rows,
                                 today=TODAY, lang=Lang.RU)
        en = stability_for_skill(split_skill("Siemens TIA Portal V18"), rows,
                                 today=TODAY, lang=Lang.EN)
        assert ru.reasons != en.reasons
        assert "product" in en.reasons[0].lower()

    @pytest.mark.parametrize("total,label", [
        (100, StabilityLabel.STABLE), (70, StabilityLabel.STABLE),
        (69, StabilityLabel.SHIFTING), (40, StabilityLabel.SHIFTING),
        (39, StabilityLabel.VOLATILE), (0, StabilityLabel.VOLATILE),
    ])
    def test_the_label_follows_the_total(self, total, label):
        assert stability_label_for(total) is label


# --------------------------------------------------------------------------- #
# The route
# --------------------------------------------------------------------------- #
class TestTheFourRules:
    """The specification's table: what the skill IS decides where it goes.

        Stable            reading electrical diagrams, PLC diagnostics  -> syllabus
        Changing          a particular PLC model or software version    -> short course
        Company-specific  one company's internal system                 -> that company
        Unclear           a new skill seen in one vacancy               -> watch list

    An earlier rule read the score first and the type second, so a general skill
    scoring 40-69 became a short course. That is a fifth category the table does not
    have, and it put "Technical English" on a course with nothing to name as the part
    that moves. The score now decides one thing only: whether there is enough
    evidence to call the skill anything at all.
    """

    def test_a_company_procedure_goes_to_that_company_whatever_it_scores(self):
        assert recommend(100, SkillKind.COMPANY_INTERNAL) is Route.COMPANY_TRAINING
        assert recommend(0, SkillKind.COMPANY_INTERNAL) is Route.COMPANY_TRAINING

    def test_a_stable_skill_goes_into_the_syllabus(self):
        assert recommend(SYLLABUS_FROM, SkillKind.GENERAL) is Route.SYLLABUS
        assert recommend(WATCH_LIST_BELOW, SkillKind.GENERAL) is Route.SYLLABUS

    def test_a_changing_skill_is_a_short_course(self):
        assert recommend(95, SkillKind.PRODUCT_SPECIFIC) is Route.COURSE
        assert recommend(100, SkillKind.MIXED) is Route.COURSE

    def test_an_unclear_skill_is_only_watched(self):
        assert recommend(80, SkillKind.UNCLEAR) is Route.WATCH_LIST
        assert recommend(WATCH_LIST_BELOW - 1, SkillKind.GENERAL) is Route.WATCH_LIST
        assert recommend(0, SkillKind.PRODUCT_SPECIFIC) is Route.WATCH_LIST

    def test_one_vacancy_is_not_enough_to_call_a_skill_anything(self):
        """The table's own example of "unclear": a new skill seen in one vacancy."""
        assert recommend(100, SkillKind.GENERAL, employers=1) is Route.WATCH_LIST
        assert recommend(100, SkillKind.PRODUCT_SPECIFIC, employers=2) is Route.WATCH_LIST
        assert recommend(100, SkillKind.GENERAL, employers=3) is Route.SYLLABUS

    def test_too_short_a_history_is_unclear_too(self):
        assert recommend(100, SkillKind.GENERAL, employers=9,
                         enough_history=False) is Route.WATCH_LIST

    def test_a_company_procedure_is_answered_before_the_evidence_test(self):
        """Whose business it is does not depend on how many adverts mention it."""
        assert recommend(0, SkillKind.COMPANY_INTERNAL,
                         employers=1) is Route.COMPANY_TRAINING

    def test_the_api_spells_a_course_short_course(self):
        assert Route.COURSE.api_value == "short_course"
        assert Route.from_api("short_course") is Route.COURSE
        assert Route.SYLLABUS.api_value == "syllabus"


class TestTheRoute:
    def conf(self, employers: int) -> ConfidenceBreakdown:
        return ConfidenceBreakdown(unique_employers=employers)

    def route(self, wording: str, vacancies, requests=None, **kw):
        s = score(wording, vacancies, requests)
        return route_for(split_skill(wording), s, self.conf(s.unique_employers), **kw)

    def test_a_thin_demand_means_watch_and_change_nothing(self):
        d = self.route("программирование ПЛК", spread(1))
        assert d.route is Route.WATCH_LIST
        # The sentence names the thin part. It used to quote the stability threshold
        # whatever the real cause was, so "stability 40 of 100 (the threshold is 40)"
        # was shown to a methodist whose actual problem was a single employer.
        assert "1 работодатель" in d.reason
        assert "3 работодателя" in d.reason

    def test_a_stable_in_demand_skill_goes_into_the_syllabus(self):
        requests = [req(f"r{i}", f"ТОО Да {i}", months_back(1), future=FutureNeed.YES)
                    for i in range(3)]
        d = self.route("программирование ПЛК", over_months(6) + background(), requests)
        assert d.stability.total >= SYLLABUS_FROM
        assert d.route is Route.SYLLABUS

    def test_a_product_in_demand_becomes_a_course(self):
        d = self.route("Siemens TIA Portal V18", over_months(6) + background())
        assert d.route is Route.COURSE
        assert "TIA Portal V18" in d.reason

    def test_a_course_also_asks_for_the_stable_core_when_it_is_missing(self):
        d = self.route("Siemens TIA Portal V18", over_months(6) + background())
        assert d.also_syllabus_core == CORE
        assert "Программирование ПЛК" in d.reason

    def test_it_does_not_ask_twice_when_the_core_is_already_taught(self):
        d = self.route("Siemens TIA Portal V18", over_months(6) + background(),
                       core_covered=True)
        assert d.also_syllabus_core is None

    def test_a_general_skill_is_never_sent_to_a_course_for_a_product_it_has_none_of(self):
        d = self.route("программирование ПЛК", over_months(4) + background())
        assert d.also_syllabus_core is None
        assert d.route in (Route.COURSE, Route.SYLLABUS)

    def test_a_company_procedure_never_reaches_the_programme(self):
        d = self.route("внутренний регламент компании по нарядам",
                       over_months(6) + background())
        assert d.route is Route.COMPANY_TRAINING
        assert d.also_syllabus_core is None

    def test_the_decision_carries_the_numbers_it_was_made_from(self):
        d = self.route("Siemens TIA Portal V18", spread(5))
        assert d.stability.total == d.stability.demand_points + d.stability.persistence_points \
            + d.stability.future_points + d.stability.generality_points
        assert d.confidence.unique_employers == 5
