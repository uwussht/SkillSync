"""Multilingual text templates shared by the pipelines.

Kept in one place so Kazakh, Russian and English stay in step, and so the UI's i18n
files (P4) have a single source to mirror. Nothing here is ever applied to a quote: a
source's own words are never translated.
"""
from __future__ import annotations

from app.ai.schemas import Lang, Level, RubricRow

LEVEL_NAME = {
    Lang.RU: {Level.BEGINNER: "начальный", Level.MIDDLE: "средний",
              Level.SENIOR: "продвинутый"},
    Lang.KK: {Level.BEGINNER: "бастапқы", Level.MIDDLE: "орта", Level.SENIOR: "жоғары"},
    Lang.EN: {Level.BEGINNER: "beginner", Level.MIDDLE: "middle", Level.SENIOR: "senior"},
}

LEVEL_CASE = {  # the form used after "на уровне …"
    Lang.RU: {Level.BEGINNER: "начальном", Level.MIDDLE: "среднем",
              Level.SENIOR: "продвинутом"},
    Lang.KK: {Level.BEGINNER: "бастапқы", Level.MIDDLE: "орта", Level.SENIOR: "жоғары"},
    Lang.EN: {Level.BEGINNER: "beginner", Level.MIDDLE: "middle", Level.SENIOR: "senior"},
}

_RUBRIC_ROWS = {
    Lang.RU: [("Полнота ответа", "Названы все существенные элементы",
               "Названы основные элементы", "Ответ фрагментарный"),
              ("Обоснование", "Каждый шаг обоснован", "Обоснованы ключевые шаги",
               "Обоснование отсутствует"),
              ("Безопасность", "Учтены требования безопасности",
               "Требования учтены частично", "Требования не учтены")],
    Lang.KK: [("Толықтығы", "Барлық маңызды элементтер аталған",
               "Негізгі элементтер аталған", "Жауап үзік-үзік"),
              ("Негіздеме", "Әр қадам негізделген", "Негізгі қадамдар негізделген",
               "Негіздеме жоқ"),
              ("Қауіпсіздік", "Қауіпсіздік талаптары ескерілген",
               "Ішінара ескерілген", "Ескерілмеген")],
    Lang.EN: [("Completeness", "All essential elements named", "Main elements named",
               "Fragmentary answer"),
              ("Justification", "Every step justified", "Key steps justified",
               "No justification"),
              ("Safety", "Safety requirements observed", "Partly observed",
               "Not observed")],
}


def rubric(lang: Lang = Lang.RU) -> list[RubricRow]:
    return [
        RubricRow(criterion=c, excellent=e, good=g, needs_work=n)
        for c, e, g, n in _RUBRIC_ROWS[lang]
    ]
