# -*- coding: utf-8 -*-
"""Shared region and occupation filters for vacancy-backed analysis."""
from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy.orm import Session

from ..models import Region, Vacancy
from .scoring import counted_vacancies
from .text import normalize


def filter_vacancies(
    db: Session,
    rows: Iterable[Vacancy],
    *,
    region: str | None = None,
    occupation_code: str | None = None,
    specialty: str | None = None,
) -> list[Vacancy]:
    """Filter vacancies by catalog-equivalent region, occupation and specialty."""
    result = list(rows)
    if specialty:
        # An advert labelled with another specialty is not evidence for this
        # programme: counting a web developer's SQL towards an automation
        # syllabus is how a match score stops meaning anything. An advert with
        # no specialty counts for every programme, so nothing a methodist
        # imported disappears for want of a label.
        wanted = normalize(specialty)
        result = [row for row in result
                  if not row.specialty_code or normalize(row.specialty_code) == wanted]
    if region:
        target = normalize(region)
        aliases = {target}
        for item in db.query(Region).all():
            names = {
                normalize(item.code), normalize(item.name_en),
                normalize(item.name_ru), normalize(item.name_kk),
            }
            if target in names:
                aliases.update(names)
        result = [row for row in result if normalize(row.region) in aliases]

    if occupation_code:
        selector = occupation_code.strip()
        if selector.startswith("name:"):
            name = normalize(selector[5:])
            result = [row for row in result if normalize(row.occupation_name) == name]
        else:
            code = normalize(selector.removeprefix("nkz_"))
            result = [row for row in result if normalize(row.occupation_code) == code]
    return result


def scoped_vacancies(
    db: Session,
    *,
    region: str | None = None,
    occupation_code: str | None = None,
    specialty: str | None = None,
    include_excluded: bool = False,
) -> list[Vacancy]:
    rows = db.query(Vacancy).all() if include_excluded else counted_vacancies(db)
    return filter_vacancies(
        db, rows, region=region, occupation_code=occupation_code, specialty=specialty
    )


def specialty_of(syllabus) -> str | None:
    """The specialty code a syllabus is analysed as, if it has one."""
    return syllabus.specialty.code if syllabus and syllabus.specialty else None