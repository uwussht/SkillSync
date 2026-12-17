import pytest

from app.ai.schemas import Quote, SourceType
from app.ai.verify import verify_quote, verify_quotes

SOURCE = (
    "Требования к кандидату:\n"
    "- опыт диагностики ПЛК  Siemens S7-300/400 не менее 2 лет\n"
    "- знание «Modbus» и Profinet\n"
    "- английский язык — intermediate\n"
)


def q(text):
    return Quote(text=text, source_type=SourceType.VACANCY, source_id="v1")


class TestVerbatimCheck:
    @pytest.mark.parametrize("text", [
        "опыт диагностики ПЛК Siemens S7-300/400",   # collapsed double space
        'знание "Modbus" и Profinet',                 # folded quote marks
        "английский язык - intermediate",             # folded em dash
        "ОПЫТ ДИАГНОСТИКИ ПЛК",                       # case
    ])
    def test_accepts_fragments_that_only_differ_in_formatting(self, text):
        assert verify_quote(text, SOURCE).ok

    @pytest.mark.parametrize("text,why", [
        ("опыт программирования ПЛК Siemens", "paraphrase"),
        ("требуется опыт диагностики ПЛК от 5 лет", "numbers changed"),
        ("", "empty"),
        ("ПЛК", "too short to be evidence"),
    ])
    def test_rejects_anything_that_changes_words(self, text, why):
        assert not verify_quote(text, SOURCE).ok, why

    def test_returns_offsets_into_the_original_source(self):
        check = verify_quote("знание «Modbus» и Profinet", SOURCE)
        assert SOURCE[check.char_start:check.char_end] == "знание «Modbus» и Profinet"

    def test_source_wording_replaces_the_models_wording(self):
        ok, _ = verify_quotes([q('знание "Modbus" и Profinet')], SOURCE)
        assert ok[0].text == "знание «Modbus» и Profinet"
        assert ok[0].verified is True

    def test_failed_quotes_are_returned_separately_and_marked_unverified(self):
        ok, bad = verify_quotes(
            [q("опыт диагностики ПЛК Siemens"), q("опыт работы с роботами Kuka")], SOURCE
        )
        assert [x.text for x in ok] == ["опыт диагностики ПЛК  Siemens"]
        assert len(bad) == 1 and bad[0].verified is False

    def test_pdf_style_line_breaks_inside_a_sentence_still_match(self):
        pdf_source = "опыт диагностики\nПЛК Siemens S7-300\nи настройки Modbus"
        assert verify_quote("опыт диагностики ПЛК Siemens S7-300", pdf_source).ok
