from app.ai.normalize import get_registry
from app.ai.normalize.dedupe import dedupe_vacancies, unique_employers
from app.ai.schemas import Vacancy


def v(id, employer, title, text="", relevant=True, posted=None):
    return Vacancy(id=id, employer=employer, title=title, raw_text=text,
                   relevant=relevant, posted_at=posted)


class TestSkillMerging:
    def test_three_languages_merge_to_one_key(self):
        reg = get_registry()
        keys = {reg.resolve(t) for t in
                ["PLC diagnostics", "Диагностика ПЛК", "ПЛК диагностикасы"]}
        assert keys == {"plc_diagnostics"}

    def test_phrase_containing_alias_resolves(self):
        assert get_registry().resolve(
            "требуется опыт поиска неисправностей ПЛК"
        ) == "plc_diagnostics"

    def test_latin_cyrillic_homoglyph_does_not_split_a_skill(self):
        # "ПЛK" with a Latin K is a real artefact of pasted job ads
        assert get_registry().resolve("Диагностика ПЛK") == "plc_diagnostics"

    def test_unrelated_text_resolves_to_nothing(self):
        assert get_registry().resolve("подводное плавание") is None

    def test_unknown_skill_is_kept_as_provisional_not_dropped(self):
        key = get_registry().resolve_or_new("роботизированная сварка")
        assert key.startswith("new:")
        assert not get_registry().is_known(key)

    def test_labels_exist_in_all_three_languages(self):
        for skill in get_registry().skills.values():
            assert set(skill.label) == {"kk", "ru", "en"}
            assert all(skill.label.values())


class TestEmployerNormalization:
    def test_legal_form_and_language_do_not_create_two_employers(self):
        reg = get_registry()
        assert reg.normalize_employer("ТОО «Тенгизшевройл»") == \
               reg.normalize_employer("Tengizchevroil LLP")

    def test_counts_employers_not_vacancies(self):
        rows = [v("1", "ТОО Тенгизшевройл", "Инженер КИПиА"),
                v("2", "Tengizchevroil LLP", "Automation engineer"),
                v("3", "АНПЗ", "Электромонтёр")]
        assert len(unique_employers(rows)) == 2

    def test_irrelevant_vacancies_do_not_count(self):
        rows = [v("1", "A", "x"), v("2", "B", "y", relevant=False)]
        assert len(unique_employers(rows)) == 1


class TestDeduplication:
    def test_same_employer_and_title_is_a_duplicate(self):
        rows = dedupe_vacancies([v("1", "ANPZ", "Инженер АСУ ТП"),
                                 v("2", "АНПЗ", "инженер асу тп")])
        assert rows[0].duplicate_of is None
        assert rows[1].duplicate_of == "1"
        assert "Duplicate of" in rows[1].excluded_reason

    def test_near_identical_body_from_same_employer_is_a_duplicate(self):
        body = "Требуется инженер. Опыт диагностики ПЛК Siemens, знание Modbus, Profinet."
        rows = dedupe_vacancies([
            v("1", "ANPZ", "Инженер АСУ ТП", body),
            v("2", "ANPZ", "Специалист по автоматизации", body + " Оплата по итогам."),
        ])
        assert rows[1].duplicate_of == "1"

    def test_same_title_at_different_employers_is_not_a_duplicate(self):
        rows = dedupe_vacancies([v("1", "ANPZ", "Инженер АСУ ТП"),
                                 v("2", "Эмбамунайгаз", "Инженер АСУ ТП")])
        assert all(r.duplicate_of is None for r in rows)

    def test_duplicates_stay_visible_and_are_excluded_from_counts(self):
        rows = dedupe_vacancies([v("1", "ANPZ", "Инженер АСУ ТП"),
                                 v("2", "АНПЗ", "Инженер АСУ ТП")])
        assert len(rows) == 2, "duplicates must remain in the list, shown as excluded"
        assert len(unique_employers(rows)) == 1

    def test_dedupe_is_stable_and_preserves_input_order(self):
        rows = [v("3", "A", "t"), v("1", "B", "t"), v("2", "A", "t")]
        assert [r.id for r in dedupe_vacancies(rows)] == ["3", "1", "2"]
