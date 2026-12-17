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


def test_a_skill_is_found_through_russian_case_endings(db, seeded):
    """Vacancies inflect every noun; the dictionary stores one form."""
    from app.models import Skill
    from app.services.skills import skill_mentioned_in

    text = ("Требуется опыт диагностики ПЛК и настройки частотных "
            "преобразователей. Работа с датчиками.")
    for key in ("plc_diagnostics", "vfd", "instrumentation"):
        skill = db.query(Skill).filter(Skill.key == key).one()
        assert skill_mentioned_in(text, skill), key


def test_stemming_does_not_invent_mentions(db, seeded):
    from app.models import Skill
    from app.services.skills import skill_mentioned_in

    text = "Требуется бухгалтер со знанием 1С, опыт работы с отчётностью."
    for key in ("plc_diagnostics", "vfd", "instrumentation", "scada"):
        skill = db.query(Skill).filter(Skill.key == key).one()
        assert not skill_mentioned_in(text, skill), key


def test_the_stemmer_keeps_unrelated_words_apart():
    """"контроллер" must not collapse onto the stem of "контроль"."""
    from app.services.text import stem

    assert stem("датчиками") == stem("датчики")
    assert stem("диагностики") == stem("диагностика")
    assert stem("частотных") == stem("частотные")
    assert stem("контроллер") != stem("контроль")
    assert stem("плк") == "плк"
    assert stem("scada") == "scada"


def test_both_sides_fold_the_same_letters_and_endings():
    """One normalizer, one folding table, one stemmer.

    These three run in sequence, and when each side folded a different set of
    look-alike letters, a suffix list built for one table stopped matching text
    folded by the other - which is how Russian case endings silently stopped
    folding on the database side once the stemmer was shared.
    """
    from app.ai.normalize.skills import skeleton, stem_token
    from app.services.text import normalize, stem

    for wording in ("Диагностика ПЛК", "частотных преобразователей",
                    "жоспарлы жөндеуді", "SCADA (WinCC)"):
        assert normalize(wording, fold_homoglyphs=True) == skeleton(wording)

    assert stem is stem_token


def test_the_kazakh_accusative_reaches_the_base_form():
    """The curated Russian list never met a Kazakh sentence until it was shared."""
    from app.services.text import stem

    assert stem(stem("жөндеуді")) == stem("жөндеу")
    assert stem("контроллер") != stem("контроль")
