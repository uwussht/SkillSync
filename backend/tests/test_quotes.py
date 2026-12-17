# -*- coding: utf-8 -*-
"""Quote verification: a quote must exist word for word in its source."""
from app.models import MentorReview, TestTask, Vacancy
from app.services.quotes import keep_verified, verify_quote


SOURCE = (
    "Инженер КИПиА, г. Атырау, вахта 15/15.\n"
    "Требования: диагностика и устранение неисправностей ПЛК Siemens S7.\n"
    "Чтение принципиальных схем обязательно."
)


def test_exact_quote_passes():
    assert verify_quote("диагностика и устранение неисправностей ПЛК Siemens S7", SOURCE)


def test_line_wrapping_is_tolerated():
    assert verify_quote("Требования: диагностика и устранение\nнеисправностей ПЛК", SOURCE)


def test_reworded_quote_is_rejected():
    assert not verify_quote("диагностика неисправностей контроллеров ПЛК", SOURCE)


def test_translated_quote_is_rejected():
    assert not verify_quote("PLC troubleshooting and repair", SOURCE)


def test_invented_quote_is_rejected():
    assert not verify_quote("Требуется сертификат OSHA 30", SOURCE)


def test_empty_and_too_short_are_rejected():
    assert not verify_quote("", SOURCE)
    assert not verify_quote("ПЛ", SOURCE)
    assert not verify_quote("диагностика", "")


def test_keep_verified_discards_failures():
    kept = keep_verified(
        ["Чтение принципиальных схем обязательно.", "Требуется высшее образование."],
        SOURCE,
    )
    assert kept == ["Чтение принципиальных схем обязательно."]


def test_every_stored_quote_exists_in_its_source(seeded, db):
    for v in db.query(Vacancy).all():
        for vs in v.skills:
            if vs.quote_verified:
                assert verify_quote(vs.quote, v.raw_text), (v.id, vs.quote)
            else:
                assert vs.quote is None
    for r in db.query(MentorReview).all():
        for rs in r.skills:
            if rs.quote_verified:
                assert verify_quote(rs.quote, r.text)
    for t in db.query(TestTask).all():
        if t.quote_verified:
            assert verify_quote(t.quote, t.test.raw_text)


def test_failed_quote_is_discarded_on_import(db):
    """A quote the importer cannot find in the text is never stored."""
    from app.services.vacancy_ingest import ingest
    row = {
        "external_id": "quote-test-1",
        "title": "Инженер АСУ (проверка цитат)",
        "employer": "ТОО «Quote Check»",
        "region": None,
        "date_posted": None,
        # 'SCADA' is claimed as a skill but never appears in the text
        "skills": ["SCADA"],
        "raw_text": "Обязанности: обслуживание щитов управления и кабельных трасс.",
    }
    result = ingest(db, [row], source="json")
    assert result["quotes_discarded"] >= 1
    v = db.query(Vacancy).filter(Vacancy.external_id == "quote-test-1").one()
    for vs in v.skills:
        assert (vs.quote is None) == (not vs.quote_verified)
        if vs.quote:
            assert verify_quote(vs.quote, v.raw_text)
