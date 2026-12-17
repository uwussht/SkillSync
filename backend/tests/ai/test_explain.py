"""The "Why?" answer: prose a methodist can read, with nothing invented in it."""
from __future__ import annotations

import pytest

from app.ai.demo import SAMPLE_TODAY
from app.ai.fixtures import (
    load_sample_courses,
    load_sample_mentor_reviews,
    load_sample_requests,
    load_sample_syllabus,
    load_sample_vacancies,
    sample_region,
)
from app.ai.pipelines import explain as ex
from app.ai.pipelines.gaps import analyze_gaps
from app.ai.pipelines.mentors import analyze_mentor_reviews
from app.ai.pipelines.requests import analyze_requests
from app.ai.pipelines.routing import decide_all
from app.ai.pipelines.vacancies import analyze_vacancies
from app.ai.schemas import Lang, Route


@pytest.fixture(scope="module")
def decisions():
    vacancies = analyze_vacancies(load_sample_vacancies(),
                                  region=sample_region()).data["vacancies"]
    requests = analyze_requests(load_sample_requests()).data["requests"]
    gaps = analyze_gaps(load_sample_syllabus(), vacancies,
                        analyze_mentor_reviews(load_sample_mentor_reviews()),
                        requests=requests, today=SAMPLE_TODAY)
    return decide_all(gaps, vacancies, requests=requests,
                      courses=load_sample_courses(), today=SAMPLE_TODAY)


class TestItAnswersWithoutAModel:
    def test_every_decision_gets_a_full_answer(self, decisions):
        for d in decisions:
            e = ex.explain_decision(d, today=SAMPLE_TODAY).data["explanation"]
            assert e.headline, d.gap.skill_key
            assert e.why, d.gap.skill_key
            assert e.what_changes, d.gap.skill_key
            assert e.what_does_not_change, d.gap.skill_key
            assert e.recheck_after, d.gap.skill_key

    @pytest.mark.parametrize("lang", list(Lang))
    def test_it_answers_in_all_three_languages(self, decisions, lang):
        e = ex.explain_decision(decisions[0], lang=lang,
                                today=SAMPLE_TODAY).data["explanation"]
        assert e.headline
        assert all(p.text for p in e.why)

    def test_it_always_says_that_nothing_is_applied_yet(self, decisions):
        """The methodist approves; the AI only suggests."""
        for d in decisions:
            for lang in Lang:
                e = ex.explain_decision(d, lang=lang,
                                        today=SAMPLE_TODAY).data["explanation"]
                assert any(ex.WORDS[lang]["nothing_applied"] == line
                           for line in e.what_does_not_change), d.gap.skill_key

    def test_only_verified_quotes_are_offered_as_sources(self, decisions):
        for d in decisions:
            e = ex.explain_decision(d, today=SAMPLE_TODAY).data["explanation"]
            assert all(s.quote.verified for s in e.sources), d.gap.skill_key

    def test_a_course_always_names_the_part_that_moves(self, decisions):
        """The specification's "Changing" row is the only road to a short course.

        An earlier rule sent a general skill with middling stability to a course too,
        which left the sentence with nothing to name: "the ask is tied to Technical
        English, and versions move" was the result. Routing by type means every
        course has a product or a release behind it, and the sentence says which.
        """
        courses = [d for d in decisions if d.route is Route.COURSE]
        assert courses, "the sample should produce short courses"
        for d in courses:
            assert d.split.changing, d.gap.skill_key
            e = ex.explain_decision(d, today=SAMPLE_TODAY).data["explanation"]
            route = [p.text for p in e.why if p.code == "route"][0]
            assert d.split.changing in route, (d.gap.skill_key, route)


class TestItPredictsNoLifespan:
    """"How many years will this skill last" is not a question the data can answer."""

    def test_the_recheck_date_is_sooner_when_demand_is_less_steady(self):
        volatile = ex.recheck_date("volatile", today=SAMPLE_TODAY)
        shifting = ex.recheck_date("shifting", today=SAMPLE_TODAY)
        stable = ex.recheck_date("stable", today=SAMPLE_TODAY)
        assert volatile < shifting < stable

    def test_an_unknown_label_still_gets_a_date(self):
        assert ex.recheck_date("something-new", today=SAMPLE_TODAY)

    def test_no_wording_promises_a_number_of_years(self, decisions):
        for d in decisions:
            for lang in Lang:
                e = ex.explain_decision(d, lang=lang,
                                        today=SAMPLE_TODAY).data["explanation"]
                blob = " ".join(
                    [e.headline, *(p.text for p in e.why), *e.what_changes]
                ).lower()
                for claim in ("лет", "жыл", "year"):
                    assert claim not in blob, (d.gap.skill_key, lang, claim)


class TestTheModelMayOnlyReword:
    """The model writes sentences. It never contributes a fact."""

    def _with_answer(self, monkeypatch, headline: str, paragraph: str = ""):
        class Fake:
            def complete_json(self, **kw):
                return (ex.ExplanationWording(headline=headline, paragraph=paragraph),
                        {"model": "fake", "error": None})

        monkeypatch.setattr(ex, "get_client", lambda: Fake())

    def test_wording_that_invents_a_lifespan_is_refused(self, decisions, monkeypatch):
        invented = "Этот навык будет актуален ещё 6 лет."
        self._with_answer(monkeypatch, invented)
        d = decisions[0]
        result = ex.explain_gap_with_ai(d.gap, d.split, today=SAMPLE_TODAY)
        assert result.data["explanation"].headline != invented
        assert result.data["explanation"].wording_from == "template"
        assert [w.code for w in result.warnings] == ["ai_wording_rejected"]

    def test_wording_that_invents_an_employer_count_is_refused(self, decisions,
                                                               monkeypatch):
        self._with_answer(monkeypatch, "Навык просят 19 работодателей региона.")
        d = decisions[0]
        result = ex.explain_gap_with_ai(d.gap, d.split, today=SAMPLE_TODAY)
        assert result.data["explanation"].wording_from == "template"

    def test_wording_about_a_protected_attribute_is_refused(self, decisions,
                                                            monkeypatch):
        self._with_answer(monkeypatch, "Рекомендуем молодых мужчин для этой темы.")
        d = decisions[0]
        result = ex.explain_gap_with_ai(d.gap, d.split, today=SAMPLE_TODAY)
        assert result.data["explanation"].wording_from == "template"

    def test_honest_rewording_is_used(self, decisions, monkeypatch):
        d = decisions[0]
        facts = ex.collect_facts(d.gap, d.split)
        good = f"Навык просят {facts.employers} работодателей, а в программе его нет."
        self._with_answer(monkeypatch, good, "Короткое объяснение без цифр.")
        result = ex.explain_gap_with_ai(d.gap, d.split, today=SAMPLE_TODAY)
        explanation = result.data["explanation"]
        assert explanation.headline == good
        assert explanation.paragraph == "Короткое объяснение без цифр."
        assert explanation.wording_from == "model"
        assert result.warnings == []

    def test_the_facts_sent_to_the_model_contain_no_quotes_to_rewrite(self, decisions):
        """Quotes stay in their source language; the model is not given them to touch."""
        d = decisions[0]
        prompt = ex.wording_prompt(ex.collect_facts(d.gap, d.split), Lang.RU)
        for source in d.gap.evidence:
            assert source.quote.text not in prompt

    def test_no_model_means_the_templated_answer_and_a_warning(self, decisions,
                                                               monkeypatch):
        class Dead:
            def complete_json(self, **kw):
                return None, {"model": "none", "error": "no key"}

        monkeypatch.setattr(ex, "get_client", lambda: Dead())
        d = decisions[0]
        result = ex.explain_gap_with_ai(d.gap, d.split, today=SAMPLE_TODAY)
        assert result.data["explanation"].headline
        assert result.data["explanation"].wording_from == "template"
        assert [w.code for w in result.warnings] == ["ai_wording_unavailable"]


class TestTheLifespanGuard:
    """One number the facts contain can still be the wrong claim.

    "6 verified quotes" and "6 years" share a 6, so the invented-number guard passed
    "Этот навык будет актуален ещё 6 лет" straight through. The claim is what is
    refused now, not the digit.
    """

    @pytest.mark.parametrize("text", [
        "Этот навык будет актуален ещё 6 лет.",
        "Навык останется востребованным 3 года.",
        "This skill will stay relevant for 5 years.",
        "Relevant over the next three years.",
        "Дағды 7 жыл бойы қажет болады.",
    ])
    def test_it_refuses_a_promised_lifespan(self, text):
        assert ex.promises_a_lifespan(text), text

    @pytest.mark.parametrize("text", [
        "Навык просят 7 работодателей, а в программе его нет.",
        "Стоит вернуться к навыку в июне.",
        "Confidence is 84 of 100 and the demand threshold is 3.",
        "Қысқа курс 24 сағатқа есептелген.",
    ])
    def test_it_allows_wording_that_claims_no_lifespan(self, text):
        assert not ex.promises_a_lifespan(text), text

    def test_the_instructions_tell_the_model_not_to_estimate_one(self):
        assert "years" in ex.EXPLAIN_INSTRUCTIONS
        assert "never estimate" in ex.EXPLAIN_INSTRUCTIONS.lower()
