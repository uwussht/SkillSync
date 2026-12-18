# -*- coding: utf-8 -*-
"""The spreadsheet export: the same table steps 5 and 6 show.

The point of the file is that it is the screen, not a second opinion - the same
rows in the same order - and that a suggestion is never quietly merged into the
programme: it carries its status in its own column.
"""
from __future__ import annotations

from openpyxl import load_workbook

from app.models import ChangeProposal
from app.services.xlsx_export import build_syllabus_xlsx

KAZAKH = "ӘҒҚҢӨҰҮҺІ әғқңөұүhі"


def _cells(path) -> list[list]:
    ws = load_workbook(str(path)).active
    return [[c.value for c in row] for row in ws.iter_rows()]


def _flat(path) -> str:
    return "\n".join(str(v) for row in _cells(path) for v in row if v is not None)


def test_every_section_topic_and_outcome_is_in_the_sheet(seeded, tmp_path):
    path = build_syllabus_xlsx(seeded, tmp_path / "s.xlsx", lang="ru")
    text = _flat(path)
    for module in seeded.modules:
        assert module.title in text
        for topic in module.topics:
            assert topic.title in text
        for outcome in module.outcomes:
            assert outcome.text in text


def test_the_rows_keep_the_order_of_the_programme(seeded, tmp_path):
    path = build_syllabus_xlsx(seeded, tmp_path / "s.xlsx", lang="ru")
    names = [row[1] for row in _cells(path) if row[1]]
    expected: list[str] = []
    for module in seeded.modules:
        expected.append(module.title)
        expected += [t.title for t in module.topics]
    # The sheet holds its own header and footer lines too; what matters is that
    # the programme's own rows appear in the programme's own order.
    positions = [names.index(title) for title in expected]
    assert positions == sorted(positions)


def test_the_footer_keeps_declared_hours_apart_from_the_sum(seeded, tmp_path, db):
    seeded.declared_total_hours = 999
    seeded.declared_theory_hours = 500
    seeded.declared_practice_hours = 499
    seeded.hours_match_declared = False
    db.commit()
    path = build_syllabus_xlsx(seeded, tmp_path / "s.xlsx", lang="ru")
    rows = _cells(path)
    summed = sum(m.theory_hours + m.practice_hours for m in seeded.modules)
    totals = [r for r in rows if r[2] == summed and r[1]]
    declared = [r for r in rows if r[2] == 999]
    assert totals and declared, "both lines are written, never one in place of the other"
    assert "⚠" in str(declared[0][1])


def test_a_suggestion_is_a_row_with_its_status_never_a_silent_edit(seeded, tmp_path, db):
    module = seeded.modules[0]
    db.add(ChangeProposal(
        syllabus_id=seeded.id, kind="add_topic", module_id=module.id,
        title="Добавить тему «Диагностика ПЛК»", status="pending",
        payload={"topic_title": "Диагностика ПЛК", "hours": 24,
                 "theory_hours": 8, "practice_hours": 16,
                 "learning_outcome": "Находит и устраняет неисправность ПЛК"},
    ))
    db.commit()
    proposals = db.query(ChangeProposal).all()
    path = build_syllabus_xlsx(seeded, tmp_path / "s.xlsx", lang="ru",
                               proposals=proposals)
    rows = _cells(path)
    row = next(r for r in rows if r[1] and "Диагностика ПЛК" in str(r[1]))
    assert row[2] == 24 and row[3] == 8 and row[4] == 16
    assert "Находит" in str(row[5])
    assert row[6] == "На рассмотрении"
    assert "Предложение ИИ" in str(row[1])


def test_kazakh_letters_survive_the_export(seeded, tmp_path, db):
    seeded.modules[0].title = f"Модуль {KAZAKH}"
    db.commit()
    path = build_syllabus_xlsx(seeded, tmp_path / "s.xlsx", lang="kk")
    assert KAZAKH in _flat(path)


def test_the_endpoint_serves_a_spreadsheet(client):
    body = client.get("/api/syllabi/1/export/xlsx?lang=ru")
    assert body.status_code == 200
    assert body.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml")
    assert body.content[:2] == b"PK"


def test_the_endpoint_refuses_an_unknown_changes_filter(client):
    assert client.get("/api/syllabi/1/export/xlsx?changes=everything").status_code == 422
