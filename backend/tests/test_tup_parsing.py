# -*- coding: utf-8 -*-
"""Parsing a real typical programme (ТУП).

The shape here is the one a ministry document actually has: sections numbered
"Раздел N.", topic rows that start with the plan table's own row number, cells
the PDF broke across lines, and the total hours stated only in the table's last
row. Before these tests the parser found nothing in such a document and the
analysis went on to score the empty result at 0 %.
"""
from app.services.extract import parse_syllabus_text

# Lines as pypdf returns them from the thematic plan of a ТУП, wrapping included.
TUP = """Министерство образования и Науки Республики Казахстан
Техническое и профессиональное образование

ТИПОВАЯ УЧЕБНАЯ ПРОГРАММА

ИНФОРМАТИКА
(естественно-математического направления)
на базе основного среднего образования

В типовой программе по информатике предусмотрено 6 разделов:
Часть 1: " Аппаратное и программное обеспечение ";
Часть 2: "Представление данных";

2. Тематический план учебной дисциплины
Наименование разделов и тем
Раздел 1. Аппаратное и программное обеспечение * * *
1 Тема 1. Аппаратное обеспечение. Характеристики
мобильных устройств
2 Тема 2. Программное обеспечение.Виртуальные машины
6
Раздел 2. Представление данных * * *
3 Тема 1. Системы счисления
4 Тема 2. Логические основы компьютера
Раздел 3. Информационные процессы и системы * * *
11 Тема 6. Современные тенденции процесса цифровизации в
Казахстане.  Портал электронного правительства
Всего по дисциплине  90 60 30
"""


def test_sections_numbered_razdel_are_modules():
    parsed = parse_syllabus_text(TUP)
    assert [m.code for m in parsed.modules] == ["M1", "M2", "M3"]
    assert parsed.modules[0].title == "Раздел 1. Аппаратное и программное обеспечение"


def test_part_lines_of_the_explanatory_note_are_not_modules():
    """"Часть 1: ..." lists the same sections again; counting it would double them."""
    parsed = parse_syllabus_text(TUP)
    assert len(parsed.modules) == 3
    assert all("Часть" not in m.title for m in parsed.modules)


def test_topic_rows_keep_their_wording_and_drop_the_row_number():
    parsed = parse_syllabus_text(TUP)
    titles = [t.title for m in parsed.modules for t in m.topics]
    assert "Системы счисления" in titles
    assert "Логические основы компьютера" in titles
    assert not any(t.startswith(("1 ", "3 ", "4 ")) for t in titles)


def test_a_cell_wrapped_over_two_lines_is_joined_back():
    parsed = parse_syllabus_text(TUP)
    titles = [t.title for m in parsed.modules for t in m.topics]
    assert "Аппаратное обеспечение. Характеристики мобильных устройств" in titles


def test_a_tail_starting_with_a_capital_is_joined_too():
    """The line breaks on "в", so the tail begins with a capital letter."""
    parsed = parse_syllabus_text(TUP)
    titles = [t.title for m in parsed.modules for t in m.topics]
    assert any(t.endswith("Портал электронного правительства") for t in titles)


def test_page_number_footers_are_not_read_as_data():
    parsed = parse_syllabus_text(TUP)
    titles = [t.title for m in parsed.modules for t in m.topics]
    assert "6" not in titles
    assert all(t.hours == 0 for m in parsed.modules for t in m.topics)


def test_the_declared_total_is_read_but_never_spread_over_modules():
    parsed = parse_syllabus_text(TUP)
    assert (parsed.declared_total_hours, parsed.declared_theory_hours,
            parsed.declared_practice_hours) == (90, 60, 30)
    # The document states no per-section hours, so none are invented.
    assert all(m.theory_hours == 0 and m.practice_hours == 0 for m in parsed.modules)
    assert "module_hours_missing" in parsed.warnings


def test_the_title_is_the_subject_not_the_ministry():
    assert parse_syllabus_text(TUP).title == "ИНФОРМАТИКА"


def test_a_document_without_a_programme_line_keeps_the_first_line_as_title():
    parsed = parse_syllabus_text("Электротехника\nМодуль 1. Основы\nТема 1. Ток — 10 ч\n")
    assert parsed.title == "Электротехника"


def test_an_unreadable_document_says_so():
    parsed = parse_syllabus_text("Какой-то текст без структуры.\nЕщё строка.\n")
    assert parsed.modules == []
    assert "no_modules_found" in parsed.warnings


def test_hours_that_do_not_add_up_are_reported():
    text = ("Модуль 1. Основы\nТема 1. Ток — 10 ч\n"
            "теория 4 практика 6\nВсего по дисциплине 90\n")
    parsed = parse_syllabus_text(text)
    assert parsed.declared_total_hours == 90
    assert "hours_mismatch" in parsed.warnings


def test_hours_that_add_up_are_not_reported():
    text = ("Модуль 1. Основы\nТема 1. Ток — 10 ч\n"
            "теория 4 практика 6\nВсего по дисциплине 10\n")
    parsed = parse_syllabus_text(text)
    assert "hours_mismatch" not in parsed.warnings


# --------------------------------------------------------------------------- #
# Learning outcomes: a DOCX keeps its table cells, a PDF does not.
# --------------------------------------------------------------------------- #
OUTCOME_TABLE = TUP + """
3. Результаты обучения и критерии оценки
№ | Разделы | Содержание раздела | Результаты обучения | Критерии оценки
1 | Аппаратное и программное обеспечение | Аппаратное обеспечение. | 1)Описать функции УУ, АЛУ и регистров памяти. | 1)Сравнивает характеристики мобильных устройств
2 | Представление данных | Системы счисления. | 1) Переводить целые числа в двоичную; 2) Использовать логические операции | 1) Кодирует информацию
"""


def test_outcomes_are_read_from_their_own_column():
    parsed = parse_syllabus_text(OUTCOME_TABLE)
    first = parsed.modules[0]
    assert [o.text for o in first.outcomes] == [
        "Описать функции УУ, АЛУ и регистров памяти"
    ]
    # the criteria column next to it is not mistaken for an outcome
    assert all("Сравнивает" not in o.text for o in first.outcomes)


def test_numbered_items_in_one_cell_become_separate_outcomes():
    parsed = parse_syllabus_text(OUTCOME_TABLE)
    assert len(parsed.modules[1].outcomes) == 2


def test_outcomes_are_tied_to_the_section_the_row_names():
    parsed = parse_syllabus_text(OUTCOME_TABLE)
    assert "двоичную" in " ".join(o.text for o in parsed.modules[1].outcomes)
    assert "no_outcomes_found" not in parsed.warnings


def test_a_pdf_without_cells_warns_instead_of_guessing():
    """Interleaved columns are left alone: a wrong outcome is worse than none."""
    parsed = parse_syllabus_text(TUP)
    assert all(m.outcomes == [] for m in parsed.modules)
    assert "no_outcomes_found" in parsed.warnings
