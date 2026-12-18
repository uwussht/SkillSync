# -*- coding: utf-8 -*-
"""Choosing the specialty an uploaded programme belongs to.

Before this, an upload that named no specialty got the configured default. An
Informatics programme was then measured against automation vacancies and scored
0 %, which reads as a verdict on the programme rather than on the data.
"""
import io

from docx import Document

from app.models import Specialty
from app.services.specialty_match import (
    MIN_SCORE,
    choose_specialty,
    demand_belongs_to_specialty,
    rank_specialties,
)

INFORMATICS = """ТИПОВАЯ УЧЕБНАЯ ПРОГРАММА
ИНФОРМАТИКА
Раздел 2. Представление данных
3 Тема 1. Системы счисления
4 Тема 2. Логические основы компьютера
Раздел 3. Информационные процессы и системы
6 Тема 1. Реляционная база данных. Bigdata.
7 Тема 2. Разработка базы данных SQL
Раздел 4. Создание и преобразование информационных объектов
23 Тема 5. HTML, CSS- каскадные таблицы стилей
Раздел 6. Компьютерные сети и информационная безопасность
35 Тема 3. Информационная безопасность.
"""

AUTOMATION = """Рабочая учебная программа
Автоматизация технологических процессов
Модуль 1. Программирование ПЛК
Тема 1. Диагностика ПЛК и устранение неисправностей — 20 ч
Тема 2. SCADA и мнемосхемы — 16 ч
Модуль 2. Контрольно-измерительные приборы
Тема 1. Калибровка датчиков — 12 ч
"""


def test_an_informatics_programme_is_recognised(db, seeded):
    choice = choose_specialty(db, INFORMATICS)
    assert choice.confident is True
    assert choice.chosen.specialty.code == "informatics"


def test_the_runner_up_is_well_behind(db, seeded):
    ranked = rank_specialties(db, INFORMATICS)
    assert ranked[0].specialty.code == "informatics"
    assert ranked[0].score > 2 * ranked[1].score


def test_an_automation_programme_is_not_called_informatics(db, seeded):
    choice = choose_specialty(db, AUTOMATION)
    assert choice.chosen.specialty.code == "industrial_automation"


def test_the_choice_carries_the_words_it_was_read_from(db, seeded):
    """"Why this specialty?" has to be answerable from the document itself."""
    best = rank_specialties(db, INFORMATICS)[0]
    assert "информатика" in best.name_hits
    assert {"sql", "boolean_logic", "information_security"} <= set(best.skill_hits)
    # the evidence is readable, not the folded form used for matching
    assert all(hit.isprintable() for hit in best.name_hits)


def test_an_unrelated_document_matches_nothing(db, seeded):
    choice = choose_specialty(db, "Расписание звонков на вторую смену.\n")
    assert choice.confident is False
    assert choice.chosen is None


def test_a_specialty_missing_from_the_catalog_is_not_forced_onto_a_neighbour(db, seeded):
    """With Informatics removed, nothing left resembles the programme."""
    db.query(Specialty).filter(Specialty.code == "informatics").delete()
    db.flush()
    choice = choose_specialty(db, INFORMATICS)
    assert choice.confident is False
    assert all(c.score < MIN_SCORE for c in rank_specialties(db, INFORMATICS))


def test_demand_from_another_trade_is_called_out(db, seeded):
    """A 0 % against another specialty's vacancies says nothing about the programme."""
    seeded.specialty = db.query(Specialty).filter(
        Specialty.code == "informatics").one()
    db.flush()
    coverage = demand_belongs_to_specialty(
        db, seeded, ["plc_programming", "scada", "hmi"])
    assert coverage["from_this_specialty"] == 0
    assert coverage["demand_is_other_specialty"] is True


def test_demand_from_the_same_trade_is_not_called_out(db, seeded):
    coverage = demand_belongs_to_specialty(
        db, seeded, ["plc_programming", "scada"])
    assert coverage["from_this_specialty"] == 2
    assert coverage["demand_is_other_specialty"] is False


# --------------------------------------------------------------------------- #
# Through the API
# --------------------------------------------------------------------------- #
def _docx(*lines: str) -> bytes:
    doc = Document()
    for line in lines:
        doc.add_paragraph(line)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


DOCX_TYPE = ("application/vnd.openxmlformats-officedocument."
             "wordprocessingml.document")


def test_upload_without_a_specialty_reads_one_from_the_document(client):
    body = client.post(
        "/api/syllabi/upload",
        files={"file": ("tup.docx", _docx(*INFORMATICS.splitlines()), DOCX_TYPE)},
        data={"language": "ru"},
    ).json()
    assert body["syllabus"]["specialty"]["code"] == "informatics"
    assert "specialty_guessed" in body["warnings"]
    match = body["specialty_match"]
    assert match["confident"] is True
    assert match["chosen"]["score"] >= MIN_SCORE
    assert match["alternatives"]            # what came second is shown too


def test_a_specialty_the_methodist_names_is_never_second_guessed(client):
    specialties = client.get("/api/specialties").json()
    automation = next(s for s in specialties if s["code"] == "industrial_automation")
    body = client.post(
        "/api/syllabi/upload",
        files={"file": ("tup.docx", _docx(*INFORMATICS.splitlines()), DOCX_TYPE)},
        data={"language": "ru", "specialty_id": str(automation["id"])},
    ).json()
    assert body["syllabus"]["specialty"]["code"] == "industrial_automation"
    assert body["specialty_match"] is None
    assert "specialty_guessed" not in body["warnings"]


def test_an_unrecognisable_document_says_the_default_was_used(client):
    body = client.post(
        "/api/syllabi/upload",
        files={"file": ("x.docx", _docx("Расписание звонков", "Вторая смена"), DOCX_TYPE)},
        data={"language": "ru"},
    ).json()
    assert "no_similar_specialty" in body["warnings"]
    assert body["specialty_match"]["confident"] is False
    assert body["syllabus"]["specialty"] is not None      # the default still stands


def test_the_ranking_is_available_for_an_uploaded_syllabus(client):
    uploaded = client.post(
        "/api/syllabi/upload",
        files={"file": ("tup.docx", _docx(*INFORMATICS.splitlines()), DOCX_TYPE)},
        data={"language": "ru"},
    ).json()["syllabus"]
    ranking = client.get(
        f"/api/syllabi/{uploaded['id']}/specialty-suggestions").json()
    codes = [c["code"] for c in ranking["candidates"]]
    assert codes[0] == "informatics"
    assert ranking["current_specialty_id"] == uploaded["specialty"]["id"]
    # every specialty is scored, so the methodist sees the whole catalog
    assert len(codes) == len(client.get("/api/specialties").json())


def test_each_specialty_dictionary_stands_on_its_own():
    """Vocabularies are compared, never merged.

    "инвертор" is a frequency inverter to an automation engineer and a logic
    gate to a programmer. Merging the dictionaries re-points wordings like that
    one and silently changes what the demand counts mean, so each specialty
    keeps its own alias index and the deployment's own stays the default.
    """
    from app.ai.normalize.skills import get_registry, get_specialty_registries

    registries = get_specialty_registries()
    assert set(registries) >= {"industrial_automation", "informatics"}
    assert get_registry().specialty == "industrial_automation"
    # the default registry is unchanged by the presence of other dictionaries
    assert set(get_registry().skills) == set(registries["industrial_automation"].skills)
    assert "sql" not in get_registry().skills


def test_a_wording_two_trades_share_resolves_within_each_trade():
    from app.ai.normalize.skills import get_specialty_registries

    registries = get_specialty_registries()
    assert registries["industrial_automation"].resolve("инвертор") == "vfd_drives"
    assert registries["informatics"].resolve("инвертор") == "boolean_logic"


def test_no_phrase_is_an_alias_of_two_skills_inside_one_specialty():
    from app.ai.normalize.skills import get_specialty_registries, skeleton

    for code, registry in get_specialty_registries().items():
        owners: dict[str, set[str]] = {}
        for key, skill in registry.skills.items():
            for alias in [*skill.aliases, *skill.label.values()]:
                owners.setdefault(skeleton(alias), set()).add(key)
        assert {p: k for p, k in owners.items() if len(k) > 1} == {}, code
