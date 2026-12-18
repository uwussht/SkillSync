# -*- coding: utf-8 -*-
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import openpyxl

DEFAULT_SHEET = "Рабочие профессии"
CODE_COL, NAME_COL = "НКЗ-2017", "Профессия"


def read_professions(path: str, sheet: str) -> list[tuple[str, str]]:
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    if sheet not in wb.sheetnames:
        raise SystemExit(f"Sheet '{sheet}' not found. Available: {wb.sheetnames}")
    rows = wb[sheet].iter_rows(values_only=True)
    header = next(rows)
    idx = {str(name).strip(): i for i, name in enumerate(header) if name}
    out, seen = [], set()
    for r in rows:
        code, name = r[idx[CODE_COL]], r[idx[NAME_COL]]
        if not code or not name:
            continue
        code, name = str(code).strip(), str(name).strip()
        if code in seen:
            continue
        seen.add(code)
        out.append((f"nkz_{code}", name))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("xlsx")
    ap.add_argument("--sheet", default=DEFAULT_SHEET)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    items = read_professions(args.xlsx, args.sheet)
    print(f"Read {len(items)} professions from sheet '{args.sheet}'")
    if args.dry_run:
        for code, name in items[:10]:
            print(f"  {code}  {name}")
        return

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from sqlalchemy import select
    from app.db import get_db
    from app.models import Specialty

    db = next(get_db())
    added = 0
    for code, name in items:
        if db.scalar(select(Specialty).where(Specialty.code == code)):
            continue
        db.add(Specialty(code=code, name_en=name, name_ru=name, name_kk=name,
                         is_sample=False))
        added += 1
    db.commit()
    print(f"Added {added}, skipped {len(items) - added} already present")


if __name__ == "__main__":
    main()