# -*- coding: utf-8 -*-
"""Reading the vacancies the project already holds.

Step 3 does not ask the methodist to paste anything. This reads what is in the
database, names the skills and keeps only the quotes that occur word for word in
the advert they are attributed to.
"""
from __future__ import annotations

from app.models import Vacancy, VacancySkill


class TestAnalyzeStoredVacancies:
    def test_it_reads_the_vacancies_already_in_the_project(self, client):
        answer = client.post("/api/vacancies/analyze")

        assert answer.status_code == 200
        summary = answer.json()["summary"]
        assert summary["read"] > 0
        assert summary["skills_found"] > 0

    def test_every_stored_quote_is_verbatim_in_its_own_advert(self, client, db):
        client.post("/api/vacancies/analyze")

        rows = db.query(VacancySkill).filter(VacancySkill.quote.isnot(None)).all()
        assert rows, "the reading should have produced quotes"
        for row in rows:
            advert = db.get(Vacancy, row.vacancy_id)
            assert row.quote in (advert.raw_text or ""), row.quote
            assert row.quote_verified is True

    def test_the_region_narrows_it_to_the_chosen_scope(self, client, db):
        regions = {v.region for v in db.query(Vacancy).all() if v.region}
        chosen = sorted(regions)[0]
        expected = db.query(Vacancy).filter(Vacancy.region == chosen).count()

        summary = client.post(f"/api/vacancies/analyze?region={chosen}").json()["summary"]

        assert summary["region"] == chosen
        assert summary["read"] == expected

    def test_reading_twice_does_not_double_the_skills(self, client, db):
        client.post("/api/vacancies/analyze")
        first = db.query(VacancySkill).count()

        client.post("/api/vacancies/analyze")
        db.expire_all()

        assert db.query(VacancySkill).count() == first

    def test_it_leaves_a_relevance_the_methodist_set(self, client, db):
        advert = db.query(Vacancy).first()
        client.post(f"/api/vacancies/{advert.id}/relevance", json={"relevant": False})

        client.post("/api/vacancies/analyze")
        db.expire_all()

        assert db.get(Vacancy, advert.id).relevant is False
