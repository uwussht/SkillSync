# -*- coding: utf-8 -*-
"""Merging different wordings of one skill across kk / ru / en."""
from app.models import Skill
from app.services.skills import match_skill, skill_mentioned_in


def test_three_languages_merge_into_one_skill(seeded, db):
    keys = set()
    for wording in ("диагностика ПЛК", "PLC diagnostics",
                    "ПЛК ақаулықтарын диагностикалау", "PLC troubleshooting"):
        m = match_skill(db, wording, create=False)
        assert m is not None, wording
        keys.add(m.skill.key)
    assert keys == {"plc_diagnostics"}


def test_near_wordings_merge(seeded, db):
    m = match_skill(db, "диагностика контроллеров ПЛК", create=False)
    assert m is not None and m.skill.key == "plc_diagnostics"


def test_unrelated_wording_does_not_merge(seeded, db):
    m = match_skill(db, "сварка металлоконструкций", create=False)
    assert m is None or m.skill.key != "plc_diagnostics"


def test_unknown_wording_creates_a_new_skill(db):
    m = match_skill(db, "монтаж оптических кроссов", create=True)
    assert m is not None and m.how == "created"
    assert db.query(Skill).filter(Skill.key == m.skill.key).one()
    db.rollback()


def test_matching_remembers_the_new_alias(seeded, db):
    m = match_skill(db, "поиск неисправностей контроллеров", create=False)
    assert m is not None and m.skill.key == "plc_diagnostics"
    assert "поиск неисправностей контроллеров" in (m.skill.aliases or [])
    db.rollback()


def test_skill_mentioned_in_handles_cyrillic_latin_mix(seeded, db):
    skill = db.query(Skill).filter(Skill.key == "scada").one()
    assert skill_mentioned_in("Конфигурирование мнемосхем SCADA (WinCC)", skill)
    assert not skill_mentioned_in("Монтаж кабельных трасс", skill)
