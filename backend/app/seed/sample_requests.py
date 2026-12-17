# -*- coding: utf-8 -*-
"""Sample company requests - labelled sample data, like everything else here.

Each one answers "Will you need this skill in 2-3 years?". Only "yes" feeds
the future-need signal of the stability score.
"""
from __future__ import annotations

SAMPLE_REQUESTS = [
    {
        "company": "ТОО «Атырау Мунай Сервис»",
        "position": "Техник КИПиА",
        "region": "Атырау",
        "months_ago": 1,
        "future_need": "yes",
        "language": "ru",
        "lines": [
            "Просим включить в программу диагностику ПЛК и поиск неисправностей.",
            "Нам нужны выпускники, умеющие читать электрические схемы.",
            "В ближайшие 2-3 года потребность в этих навыках сохранится.",
        ],
    },
    {
        "company": "ТОО «Каспий Инжиниринг»",
        "position": "Инженер АСУ ТП",
        "region": "Атырау",
        "months_ago": 3,
        "future_need": "yes",
        "language": "ru",
        "lines": [
            "Требуется диагностика ПЛК на уровне самостоятельного поиска неисправностей.",
            "Также нужны навыки работы со SCADA и промышленными сетями.",
        ],
    },
    {
        "company": "AO «Эмбамунайгаз»",
        "position": "Электромонтёр",
        "region": "Атырау",
        "months_ago": 5,
        "future_need": "yes",
        "language": "ru",
        "lines": [
            "Нужна диагностика ПЛК и настройка частотных преобразователей.",
            "Через 2-3 года эти навыки будут нужны ещё больше.",
        ],
    },
    {
        "company": "«Жайық Сервис» ЖШС",
        "position": "Автоматтандыру инженері",
        "region": "Атырау",
        "months_ago": 7,
        "future_need": "not_sure",
        "language": "kk",
        "lines": [
            "Бағдарламаға SCADA жүйелерімен жұмысты қосуды сұраймыз.",
            "Болашақта қажеттілік туралы әзірге айта алмаймыз.",
        ],
    },
    {
        "company": "ТОО «Атырау НПЗ Сервис»",
        "position": "Инженер-программист",
        "region": "Атырау",
        "months_ago": 2,
        "future_need": "no",
        "language": "ru",
        "lines": [
            "Нужна внутренняя система отчётности компании — обучаем сами.",
            "Через 2-3 года этот навык нам не потребуется.",
        ],
    },
    {
        "company": "ТОО «Темир Автоматика»",
        "position": "Инженер-наладчик",
        "region": "Атырау",
        "months_ago": 2,
        "future_need": "yes",
        "language": "ru",
        "lines": [
            "Наши линии работают на Siemens TIA Portal V18.",
            "Нужны выпускники, знакомые с этой средой программирования.",
        ],
    },
    {
        "company": "ТОО «Каспий Инжиниринг»",
        "position": "Инженер АСУ ТП",
        "region": "Атырау",
        "months_ago": 4,
        "future_need": "not_sure",
        "language": "ru",
        "lines": [
            "Часть проектов ведём в TIA Portal, часть — в другой среде.",
        ],
    },
]
