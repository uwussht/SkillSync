# -*- coding: utf-8 -*-
"""Deduplication and unique-employer counting."""
from app.models import Skill, Vacancy
from app.services.dedupe import duplicate_reason, mark_duplicates
from app.services.scoring import (
    counted_vacancies,
    in_demand_skill_ids,
    unique_employers_per_skill,
)
from app.services.text import employer_key

# The sample set now covers more than one specialty, and the AI fixtures read the
# deployment's own. Comparisons against them scope to the same adverts.
AUTOMATION = "industrial_automation"


def _automation(db):
    return db.query(Vacancy).filter(Vacancy.specialty_code == AUTOMATION).all()


def test_sample_data_has_three_duplicates(seeded, db):
    rows = _automation(db)
    assert len(rows) == 25
    assert sum(1 for v in rows if v.duplicate_of_id) == 3
    assert sum(1 for v in rows if not v.relevant) == 4


def test_duplicates_are_excluded_but_still_visible(seeded, db):
    dups = db.query(Vacancy).filter(Vacancy.duplicate_of_id.isnot(None)).all()
    assert dups, "duplicates must stay in the database"
    for v in dups:
        assert v.counts_towards_demand is False
        assert v.duplicate_reason                      # shown to the methodist


def test_counted_vacancies_exclude_duplicates_and_irrelevant(seeded, db):
    counted = [v for v in counted_vacancies(db) if v.specialty_code == AUTOMATION]
    assert len(counted) == 25 - 3 - 4


def test_employer_key_ignores_legal_form_noise():
    assert employer_key("ТОО «Каспий Инжиниринг»") == employer_key("Каспий Инжиниринг")
    assert employer_key("Delta Instrumentation LLP") == employer_key("Delta Instrumentation")
    assert employer_key("ТОО «Атырау Транс»") != employer_key("ТОО «Каспий Инжиниринг»")


def test_employers_counted_once_per_employer_not_per_vacancy(seeded, db):
    skill = db.query(Skill).filter(Skill.key == "plc_diagnostics").one()
    per_skill = unique_employers_per_skill(db)
    emps = per_skill[skill.id]
    supporting = [v for v in counted_vacancies(db)
                  if any(vs.skill_id == skill.id for vs in v.skills)]
    # one employer posts two different vacancies for the same skill
    assert len(supporting) > len(emps)
    assert len(emps) >= 5


def test_in_demand_needs_three_unique_employers(seeded, db):
    demand = in_demand_skill_ids(db)
    per_skill = unique_employers_per_skill(db)
    for sid in demand:
        assert len(per_skill[sid]) >= 3
    for sid, emps in per_skill.items():
        if len(emps) < 3:
            assert sid not in demand


def test_duplicate_reason_requires_same_employer(db):
    a = Vacancy(title="Инженер КИПиА", employer="ТОО «Альфа»",
                employer_key=employer_key("ТОО «Альфа»"), raw_text="диагностика ПЛК")
    b = Vacancy(title="Инженер КИПиА", employer="ТОО «Бета»",
                employer_key=employer_key("ТОО «Бета»"), raw_text="диагностика ПЛК")
    assert duplicate_reason(a, b) is None


def test_new_import_is_deduped_against_stored_rows(seeded, db):
    from app.services.vacancy_ingest import ingest
    row = {
        "external_id": "atr-1001",
        "title": "Инженер КИПиА",
        "employer": "ТОО «Тенгизшевройл-Сервис»",
        "region": "Atyrau",
        "date_posted": None,
        "skills": ["диагностика ПЛК"],
        "raw_text": "Требования: диагностика и устранение неисправностей ПЛК Siemens S7.",
    }
    before = db.query(Vacancy).filter(Vacancy.duplicate_of_id.isnot(None)).count()
    result = ingest(db, [row], source="json")
    assert result["duplicates_excluded"] == 1
    assert db.query(Vacancy).filter(Vacancy.duplicate_of_id.isnot(None)).count() == before + 1


def test_the_database_and_the_ai_layer_exclude_the_same_adverts(seeded, db):
    """Both sides ask app/ai/normalize/dedupe.duplicate_match, so both must agree.

    Every stored advert is put back through the shared rules as the plain Posting
    they take. Whatever the database excluded, the shared checker must also call a
    duplicate of the same original - otherwise the methodist would see a different
    demand count depending on which screen they opened.
    """
    from app.ai.normalize.dedupe import duplicate_match
    from app.services.dedupe import _posting

    rows = db.query(Vacancy).order_by(Vacancy.id).all()
    by_id = {v.id: v for v in rows}
    duplicates = [v for v in rows if v.duplicate_of_id]
    assert duplicates, "the sample data is meant to contain duplicates"

    for v in duplicates:
        original = by_id[v.duplicate_of_id]
        assert duplicate_match(_posting(v), _posting(original)), (v.id, original.id)

    # And nothing the database kept is a duplicate of an earlier kept advert.
    kept = [v for v in rows if not v.duplicate_of_id]
    for index, v in enumerate(kept):
        for other in kept[:index]:
            assert duplicate_match(_posting(v), _posting(other)) is None, (v.id, other.id)


def test_a_repost_with_a_line_added_is_still_the_same_advert(db):
    """The rule the first database-side draft got wrong.

    Token overlap punishes appended text, so a repost with one extra requirement
    looked like a new advert. The shared checker also accepts the case where the
    shorter body stands almost whole inside the longer one.
    """
    body = ("Требования: диагностика и устранение неисправностей ПЛК Siemens S7, "
            "чтение принципиальных схем, настройка контуров регулирования.")
    first = Vacancy(title="Инженер КИПиА", employer="ТОО «Гамма»",
                    employer_key=employer_key("ТОО «Гамма»"), raw_text=body)
    repost = Vacancy(title="Инженер КИПиА", employer="ТОО «Гамма»",
                     employer_key=employer_key("ТОО «Гамма»"),
                     raw_text=body + " Опыт работы от двух лет.")
    assert duplicate_reason(repost, first)


def test_both_sides_read_one_sample_set(seeded, db):
    """The database and the AI layer load the same adverts from the same file.

    They used to hold parallel sample sets - 25 adverts each, different employers,
    different ids - so the two screens showed the same rules over different
    evidence. Comparing ids is the point: if the two ever diverge again, this fails.
    """
    from app.ai.fixtures import load_sample_vacancies, sample_region
    from app.ai.pipelines.vacancies import analyze_vacancies

    stored = _automation(db)
    analyzed = analyze_vacancies(load_sample_vacancies(), region=sample_region())
    rows = analyzed.data["vacancies"]

    assert {v.external_id for v in stored} == {v.id for v in rows}
    assert len(stored) == len(rows)

    # And the same verdicts, not merely the same adverts.
    assert ({v.external_id for v in stored if v.duplicate_of_id}
            == set(analyzed.data["duplicates"]))
    assert ({v.external_id for v in stored if not v.relevant}
            == set(analyzed.data["irrelevant"]))
    assert (sum(1 for v in stored if v.counts_towards_demand)
            == analyzed.data["counted"])


def test_both_sides_date_an_advert_the_same(seeded, db):
    """One reference date, or every score that reads an age would differ."""
    from app.ai.fixtures import load_sample_vacancies

    stored = {v.external_id: v.date_posted for v in _automation(db)}
    for vacancy in load_sample_vacancies():
        assert stored[vacancy.id] == vacancy.posted_at, vacancy.id
