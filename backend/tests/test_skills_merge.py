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
    for key in ("plc_diagnostics", "vfd_drives", "sensors_actuators"):
        skill = db.query(Skill).filter(Skill.key == key).one()
        assert skill_mentioned_in(text, skill), key


def test_stemming_does_not_invent_mentions(db, seeded):
    from app.models import Skill
    from app.services.skills import skill_mentioned_in

    text = "Требуется бухгалтер со знанием 1С, опыт работы с отчётностью."
    for key in ("plc_diagnostics", "vfd_drives", "sensors_actuators", "scada"):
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


def test_both_sides_use_one_skill_dictionary(seeded, db):
    """One vocabulary, or a gap on one screen is a different gap on the other.

    There were two lists: 14 keys in app/seed/vocabulary.py against 20 in
    app/ai/data/skills.json, and only 6 shared. "industrial_safety" here was
    "hse_industrial_safety" there, "vfd" was "vfd_drives", "instrumentation" was
    "sensors_actuators". The two agreed only where the keys happened to coincide.
    """
    from app.ai.normalize.skills import get_registry, get_specialty_registries

    stored = {s.key for s in db.query(Skill).all()}
    # One catalog for the whole college: the vocabulary of every specialty it
    # teaches, and nothing invented beside them. The dictionaries stay separate
    # for matching; what is shared is the list of skills that exist.
    everything = {key for r in get_specialty_registries().values() for key in r.skills}
    assert stored == everything
    assert set(get_registry().skills) <= stored


def test_the_demand_count_agrees_for_every_labelled_skill(seeded, db):
    """The same adverts, the same dictionary, so the same employers per skill.

    The two sides reach it differently - the database links the sample's labels,
    the AI side extracts from the text - so this only holds while the labels name
    every mention the adverts really make. They now do; TestTheLabelsThemselves
    in tests/ai/test_vacancy_pipeline.py is what keeps them honest.
    """
    from app.ai.fixtures import load_sample_vacancies, sample_region
    from app.ai.normalize.dedupe import counted
    from app.ai.pipelines.vacancies import analyze_vacancies
    from app.services.scoring import unique_employers_per_skill

    # The AI fixtures read the deployment's own specialty, so the comparison is
    # over the same adverts: another specialty's demand belongs to another
    # programme and is counted separately.
    from app.models import Vacancy
    from app.services.scoring import counted_vacancies

    automation = [v for v in counted_vacancies(db)
                  if v.specialty_code == "industrial_automation"]
    by_id = {s.id: s.key for s in db.query(Skill).all()}
    from_db = {by_id[sid]: len(emps)
               for sid, emps in unique_employers_per_skill(db, automation).items()}

    rows = analyze_vacancies(load_sample_vacancies(), region=sample_region())
    from_ai: dict[str, set[str]] = {}
    for vacancy in counted(rows.data["vacancies"]):
        for mention in vacancy.skills:
            from_ai.setdefault(mention.canonical, set()).add(
                vacancy.employer_key or vacancy.employer
            )

    for key in sorted(set(from_db) | set(from_ai)):
        assert from_db.get(key, 0) == len(from_ai.get(key, ())), key


def test_every_demo_answer_still_matches_a_live_skill_key(seeded, db):
    """The API's demo answers are keyed by skill key, which the merge renamed.

    `app/seed/demo_ai/lesson_plan__<key>.json` is looked up by the skill's key, so
    renaming "technical_english" to "english_technical" in the vocabulary merge left
    a hand-written lesson plan in the repo that nothing could ever find: the screen
    silently showed the generic default instead. `skill_split__tia_portal_v18.json`
    was orphaned the same way when that key was dropped.
    """
    import pathlib

    from app.models import Skill

    demo_dir = pathlib.Path(__file__).resolve().parents[1] / "app" / "seed" / "demo_ai"
    keys = {s.key for s in db.query(Skill).all()}
    orphans = []
    for path in sorted(demo_dir.glob("*.json")):
        task, _, suffix = path.stem.partition("__")
        if suffix and suffix != "default" and suffix not in keys:
            orphans.append(path.name)
    assert orphans == [], f"demo answers nothing can reach: {orphans}"
