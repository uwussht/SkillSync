# -*- coding: utf-8 -*-
"""Company requests: evidence in a company's own words, never demand on its own."""
from datetime import date

from app.ai.fixtures import load_sample_requests
from app.ai.pipelines.requests import analyze_request, analyze_requests, request_employers
from app.ai.schemas import CompanyRequest, Lang, RequestStatus, SkillKind, SourceType


def request(text: str, *, title: str = "", company: str = "ТОО «Тест»") -> CompanyRequest:
    return CompanyRequest(id="r1", company=company, title=title, text=text,
                          created_at=date(2026, 5, 1), lang=Lang.RU)


class TestReadingARequest:
    def test_it_finds_the_skill_the_company_names(self):
        r = analyze_request(request("Нужна диагностика ПЛК на учебном стенде."))
        assert [s.canonical for s in r.skills] == ["plc_diagnostics"]

    def test_every_quote_is_verbatim_from_the_request(self):
        r = analyze_request(request("Нужна диагностика ПЛК на учебном стенде."))
        for quote in r.quotes:
            assert quote.text in f"{r.title}\n{r.text}"
            assert quote.verified

    def test_the_quote_is_marked_as_coming_from_a_request(self):
        r = analyze_request(request("Нужна диагностика ПЛК."))
        assert all(q.source_type is SourceType.COMPANY_REQUEST for q in r.quotes)
        assert all(q.employer == "ТОО «Тест»" for q in r.quotes)

    def test_a_request_naming_nothing_we_know_yields_nothing(self):
        r = analyze_request(request("Спасибо за сотрудничество."))
        assert r.skills == [] and r.quotes == []

    def test_a_request_is_split_like_any_other_wording(self):
        r = analyze_request(request("Мы перешли на Siemens TIA Portal V18, "
                                    "выпускники не умеют программировать ПЛК в нём."))
        split = next(s for s in r.splits if s.changing)
        assert split.stable_core == "plc_programming"
        assert split.changing == "TIA Portal V18"
        # The sentence names the skill as well as the product, so it is MIXED:
        # the ability to programme a PLC survives the move to V19.
        assert split.kind is SkillKind.MIXED
        assert split.version == "V18"

    def test_the_same_ask_twice_is_one_split(self):
        r = analyze_request(request("Нужен TIA Portal V18. Повторяю: нужен TIA Portal V18."))
        changing = [s for s in r.splits if s.changing == "TIA Portal V18"]
        assert len(changing) == 1


class TestEvidenceNotDemand:
    def test_requests_name_the_companies_that_asked(self):
        requests = analyze_requests(load_sample_requests()).data["requests"]
        assert request_employers(requests, "plc_programming") == {
            "ТОО «Каспий Инжиниринг»", "ТОО «Темир Автоматика»",
        }

    def test_a_request_does_not_raise_the_unique_employer_count(self):
        """One company writing in is one voice, not demand across the region."""
        from app.ai.pipelines.vacancies import analyze_vacancies
        from app.ai.fixtures import load_sample_vacancies
        from app.ai.scoring import confidence_for_skill

        vacancies = analyze_vacancies(load_sample_vacancies()).data["vacancies"]
        before = confidence_for_skill("plc_programming", vacancies,
                                      today=date(2026, 6, 1)).unique_employers
        analyze_requests(load_sample_requests())
        after = confidence_for_skill("plc_programming", vacancies,
                                     today=date(2026, 6, 1)).unique_employers
        assert before == after


class TestTheSampleRequests:
    def test_every_request_is_read_with_at_least_one_quote(self):
        result = analyze_requests(load_sample_requests())
        requests = result.data["requests"]
        assert len(requests) == 8
        assert result.data["quotes_verified"] >= len(requests)
        assert all(r.quotes for r in requests)

    def test_they_start_as_new_and_are_labelled_samples(self):
        for r in load_sample_requests():
            assert r.status is RequestStatus.NEW and r.is_sample

    def test_the_kazakh_requests_are_read_too(self):
        requests = analyze_requests(load_sample_requests()).data["requests"]
        kk = [r for r in requests if r.lang is Lang.KK]
        assert len(kk) == 2
        found = {s.canonical for r in kk for s in r.skills}
        assert found == {"scada", "maintenance_planning"}
        assert all(r.quotes and r.quotes[0].lang is Lang.KK for r in kk)

    def test_the_product_asks_are_reported(self):
        result = analyze_requests(load_sample_requests())
        assert "TIA Portal V18" in result.data["product_specific"]

    def test_reading_requests_needs_no_model(self, monkeypatch):
        import app.ai.llm as llm

        def explode(*a, **k):
            raise AssertionError("the request pipeline must not call the model")

        monkeypatch.setattr(llm.LLMClient, "_post", explode)
        assert analyze_requests(load_sample_requests()).data["requests"]
