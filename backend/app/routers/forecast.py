# -*- coding: utf-8 -*-
"""Read-only occupation demand forecast from the published Excel workbook."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
import re
from typing import Any

import openpyxl
from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/api/forecast", tags=["forecast"])
WORKBOOK = (
    Path(__file__).resolve().parents[3]
    / "data"
    / "forecast"
    / "professions_forecast_2026_2035.xlsx"
)

REGION_ALIASES = {
    "atyrau": "Атырауская область",
    "атырау": "Атырауская область",
    "astana": "Г.Астана",
    "астана": "Г.Астана",
    "almaty": "Г.Алматы",
    "алматы": "Г.Алматы",
    "shymkent": "Г.Шымкент",
    "шымкент": "Г.Шымкент",
}


def _key(value: Any) -> str:
    return " ".join(str(value or "").strip().casefold().replace("ё", "е").split())


def _number(value: Any) -> int | float | None:
    if value is None or value == "":
        return None
    return int(value) if isinstance(value, (int, float)) and int(value) == value else value


def _row_dict(headers: tuple[Any, ...], values: tuple[Any, ...]) -> dict[str, Any]:
    return {str(header).strip(): values[index] for index, header in enumerate(headers) if header}


@lru_cache(maxsize=1)
def _load_forecast() -> tuple[dict[str, dict[str, Any]], dict[tuple[str, str], dict[str, Any]]]:
    """Load both workbook views once per process; API calls only look up cached rows."""
    workbook = openpyxl.load_workbook(WORKBOOK, read_only=True, data_only=True)
    try:
        national_sheet = workbook["Все профессии"]
        rows = national_sheet.iter_rows(values_only=True)
        national_headers = next(rows)
        national: dict[str, dict[str, Any]] = {}
        for values in rows:
            row = _row_dict(national_headers, values)
            code = str(row.get("НКЗ-2017") or "").strip()
            if code:
                national[code] = row

        regional_sheet = workbook["По регионам"]
        rows = regional_sheet.iter_rows(values_only=True)
        regional_headers = next(rows)
        regional: dict[tuple[str, str], dict[str, Any]] = {}
        for values in rows:
            row = _row_dict(regional_headers, values)
            code = str(row.get("НКЗ-2017") or "").strip()
            region = str(row.get("Регион") or "").strip()
            if code and region:
                regional[(_key(region), code)] = row
        return national, regional
    finally:
        workbook.close()


def _scenario(row: dict[str, Any] | None) -> dict[str, int | float | None] | None:
    if row is None:
        return None
    return {
        "base": _number(row.get("Базовый") or row.get("Спрос 2026-2035, базовый")),
        "optimistic": _number(row.get("Оптимистичный")),
        "pessimistic": _number(row.get("Пессимистичный")),
    }


def occupation_name_for(code: str) -> str | None:
    """Resolve an NKZ code to the workbook's profession label."""
    try:
        row = _load_forecast()[0].get(code.removeprefix("nkz_").strip())
    except (OSError, KeyError, ValueError):
        return None
    return str(row["Профессия"]) if row and row.get("Профессия") else None


@router.get("/{specialty_code}")
def get_forecast(specialty_code: str, region: str | None = None) -> dict:
    """Return external national and regional demand, never used in evidence scores."""
    code = specialty_code.removeprefix("nkz_").strip()
    if not re.fullmatch(r"\d{4}-\d", code):
        raise HTTPException(
            422,
            "forecast requires an NKZ-2017 occupation code (for example 5414-9); "
            "education specialty codes do not have an automatic occupation mapping",
        )
    try:
        national_rows, regional_rows = _load_forecast()
    except (OSError, KeyError, ValueError) as exc:
        raise HTTPException(503, "Forecast workbook is unavailable or invalid") from exc

    row = national_rows.get(code)
    if row is None:
        raise HTTPException(404, "occupation not found in forecast")

    regional_row = None
    if region and region.strip():
        normalized_region = _key(region)
        workbook_region = REGION_ALIASES.get(normalized_region, region.strip())
        regional_row = regional_rows.get((_key(workbook_region), code))

    return {
        "code": code,
        "profession": row.get("Профессия"),
        "group": row.get("Группа занятий"),
        "years": "2026-2035",
        "demand": _scenario(row),
        "top100_rank": _number(row.get("Место в топ-100 по РК")),
        "region": region,
        "regional_demand": _scenario(regional_row),
        "description": row.get("Описание (что делать надо)"),
        "requirements": row.get("Требования (что знать и уметь надо)"),
        "source": "External national forecast",
    }