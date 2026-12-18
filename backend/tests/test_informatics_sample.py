# -*- coding: utf-8 -*-
"""The Informatics sample adverts, and keeping two specialties apart.

The college teaches more than one specialty, so the sample data covers more than
one. The risk that comes with it is quiet: a web developer's SQL counted towards
an automation syllabus would raise its match score without anyone asking for it.
Every advert therefore carries the specialty it was collected for, and the
analysis only reads its own.
"""
from app.models import Skill, Specialty, Syllabus, Vacancy
from app.services.scoring import in_demand_skill_ids, unique_employers_per_skill
from app.services.vacancy_scope import scoped_vacancies

AUTOMATION = "industrial_automation"
INFORMATICS = "informatics"


def test_both_specialties_are_seeded(seeded, db):
    counts = {code: db.query(Vacancy).filter(Vacancy.specialty_code == code).count()
              for code in (AUTOMATION, INFORMATICS)}
    assert counts == {AUTOMATION: 25, INFORMATICS: 16}


def test_an_advert_without_a_specialty_counts_for_everyone(seeded, db):
    """An imported advert belongs to no programme until someone says so."""
    db.add(Vacancy(title="Инженер", employer="ТОО «Новая»", employer_key="новая",
                   region="Атырау", raw_text="Любые требования.", relevant=True))
    db.flush()
    for code in (AUTOMATION, INFORMATICS):
        titles = {v.title for v in scoped_vacancies(db, specialty=code)}
        assert "Инженер" in titles
    db.rollback()


def test_one_specialty_never_counts_towards_the_other(seeded, db):
    automation = scoped_vacancies(db, specialty=AUTOMATION)
    informatics = scoped_vacancies(db, specialty=INFORMATICS)
    assert {v.external_id for v in automation} & {v.external_id for v in informatics} == set()
    assert all(v.external_id.startswith(("atr-", "ast-")) for v in automation)
    assert all(v.external_id.startswith(("inf-", "ast-")) for v in informatics)


def test_automation_demand_is_unchanged_by_the_new_adverts(seeded, db):
    """The existing demo must read exactly as it did before Informatics arrived."""
    by_id = {s.id: s.key for s in db.query(Skill).all()}
    demand = {by_id[sid] for sid in
              in_demand_skill_ids(db, scoped_vacancies(db, specialty=AUTOMATION))}
    assert demand == {
        "electrical_drawings", "english_technical", "hmi", "hse_industrial_safety",
        "industrial_networks", "instrumentation_calibration", "plc_diagnostics",
        "plc_programming", "scada", "sensors_actuators", "technical_documentation",
        "vfd_drives",
    }


def test_informatics_demand_comes_from_its_own_adverts(seeded, db):
    by_id = {s.id: s.key for s in db.query(Skill).all()}
    demand = {by_id[sid] for sid in
              in_demand_skill_ids(db, scoped_vacancies(db, specialty=INFORMATICS))}
    # ">= 3 unique employers" is the rule, so these and not the whole dictionary
    assert demand == {"sql", "information_security", "relational_databases",
                      "computer_networks"}
    assert "plc_programming" not in demand


def test_the_threshold_still_bites(seeded, db):
    """A skill one or two employers ask for is not yet demand."""
    by_id = {s.id: s.key for s in db.query(Skill).all()}
    rows = scoped_vacancies(db, specialty=INFORMATICS)
    per_skill = {by_id[sid]: len(e) for sid, e in unique_employers_per_skill(db, rows).items()}
    assert per_skill["web_development"] == 2
    assert "web_development" not in {by_id[s] for s in in_demand_skill_ids(db, rows)}


def test_duplicates_and_other_regions_are_detected_not_declared(seeded, db):
    rows = db.query(Vacancy).filter(Vacancy.specialty_code == INFORMATICS).all()
    assert sum(1 for v in rows if v.duplicate_of_id) == 2
    assert sum(1 for v in rows if not v.relevant) == 2
    # the Astana advert is marked irrelevant by region, not by trade
    astana = next(v for v in rows if v.external_id == "ast-3002")
    assert astana.relevant is False and "Астана" in (astana.relevance_reason or "")


def test_every_label_is_quoted_from_the_advert_it_came_from(seeded, db):
    """A skill is evidence only if the wording really stands in the advert."""
    rows = db.query(Vacancy).filter(Vacancy.specialty_code == INFORMATICS).all()
    labelled = [vs for v in rows for vs in v.skills]
    assert labelled
    for vs in labelled:
        assert vs.quote_verified is True, vs.raw_name
        assert vs.quote and vs.quote in vs.vacancy.raw_text


def test_an_informatics_syllabus_is_analysed_against_informatics_adverts(client):
    """End to end: the gap analysis reads the syllabus's own specialty."""
    specialties = client.get("/api/specialties").json()
    informatics = next(s for s in specialties if s["code"] == INFORMATICS)
    syllabi = client.get("/api/syllabi").json()
    sample_id = syllabi[0]["id"]

    body = client.post(f"/api/syllabi/{sample_id}/analyze").json()
    assert body["specialty_coverage"]["demand_is_other_specialty"] is False
    automation_gaps = set(body["match_score"]["missing_skills"])

    # the same syllabus relabelled is measured against the other trade's adverts
    from app.db import SessionLocal
    session = SessionLocal()
    syllabus = session.get(Syllabus, sample_id)
    syllabus.specialty_id = informatics["id"]
    session.commit()
    session.close()

    after = client.post(f"/api/syllabi/{sample_id}/analyze").json()
    assert set(after["match_score"]["missing_skills"]) != automation_gaps
    assert set(after["match_score"]["missing_skills"]) <= {
        "sql", "information_security", "relational_databases", "computer_networks"}
